"""Firewall inspection API endpoints."""

import time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from app.core.rate_limit import rate_limit
from app.database import get_db
from app.dependencies import get_optional_user
from app.models.user import User
from app.config import settings
from app.schemas.firewall import (
    AnalyzePromptRequest,
    AnalyzePromptResponse,
    BatchAnalyzeRequest,
    BatchAnalyzeResponse,
)
from app.services.firewall_service import firewall_service
from app.services.session_risk import ANON_SESSION_COOKIE, resolve_http_conversation_id

router = APIRouter(prefix="/api/firewall", tags=["Firewall"])


@router.post(
    "/analyze",
    response_model=AnalyzePromptResponse,
    summary="Analyze prompt security",
    dependencies=[Depends(rate_limit("analyze", "RATE_LIMIT_ANALYZE_MAX"))],
)
async def analyze_prompt(
    request: AnalyzePromptRequest,
    http_request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Evaluate prompt against Layer 1 rules, access control policies, and Layer 2 ML classifier."""
    verified_username = (
        current_user.username if (current_user is not None and current_user.is_active) else None
    )
    existing_anon_sid = http_request.cookies.get(ANON_SESSION_COOKIE)
    effective_cid, new_anon_sid = resolve_http_conversation_id(
        requested_cid=request.conversation_id,
        verified_username=verified_username,
        existing_anon_sid=existing_anon_sid,
        mint_if_missing=False,
    )
    if new_anon_sid is not None:
        response.set_cookie(
            key=ANON_SESSION_COOKIE,
            value=new_anon_sid,
            httponly=True,
            samesite="lax",
            secure=settings.is_production,
            max_age=86400,
        )
    if effective_cid != request.conversation_id:
        request = request.model_copy(update={"conversation_id": effective_cid})

    return await firewall_service.analyze_prompt(
        request,
        db=db,
        authenticated_user=current_user,
    )


@router.post(
    "/analyze-batch",
    response_model=BatchAnalyzeResponse,
    summary="Batch prompt security inspection",
    dependencies=[Depends(rate_limit("analyze_batch", "RATE_LIMIT_BATCH_MAX"))],
)
async def analyze_prompt_batch(
    request: BatchAnalyzeRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Evaluate multiple prompts in a single request."""
    if len(request.prompts) > settings.MAX_BATCH_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"Batch size exceeds maximum limit of {settings.MAX_BATCH_SIZE} prompts."
        )

    start_time = time.perf_counter()
    results = []
    allowed_cnt = 0
    blocked_cnt = 0
    review_cnt = 0

    for p in request.prompts:
        single_req = AnalyzePromptRequest(prompt=p, forward_to_llm=False)
        res = await firewall_service.analyze_prompt(
            single_req,
            db=db,
            authenticated_user=current_user,
        )
        results.append(res)
        if res.decision == "ALLOW":
            allowed_cnt += 1
        elif res.decision == "BLOCK":
            blocked_cnt += 1
        else:
            review_cnt += 1

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    return BatchAnalyzeResponse(
        total=len(request.prompts),
        allowed=allowed_cnt,
        blocked=blocked_cnt,
        review=review_cnt,
        processing_time_ms=round(elapsed_ms, 2),
        results=results,
    )
