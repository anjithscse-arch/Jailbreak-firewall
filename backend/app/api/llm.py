"""LLM Gateway Chat endpoint with mandatory firewall interception."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from app.config import settings
from app.core.rate_limit import rate_limit
from app.database import get_db
from app.dependencies import get_optional_user
from app.models.user import User
from app.schemas.firewall import ChatRequest, ChatResponse, ChatMessage, AnalyzePromptRequest
from app.services.firewall_service import firewall_service
from app.services.session_risk import ANON_SESSION_COOKIE, resolve_http_conversation_id

router = APIRouter(prefix="/api/llm", tags=["LLM Gateway"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Secure chat with LLM",
    dependencies=[Depends(rate_limit("chat", "RATE_LIMIT_CHAT_MAX"))],
)
async def chat_gateway(
    request: ChatRequest,
    http_request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Inspect conversation turns via the firewall before routing the final turn to the upstream LLM.

    Two modes:
    * Stateful (valid server-signed ``conversation_id`` supplied): earlier turns are already in the
      audit log, so only the newest user message is inspected; multi-turn risk is read from that history.
    * Stateless (no/invalid/cross-user ``conversation_id``): every user message in the payload is
      inspected in order under a freshly minted server-signed conversation id bound to this caller.
    """
    user_messages = [m.content for m in request.messages if m.role == "user" and m.content]

    if not user_messages:
        raise HTTPException(status_code=400, detail="No user message found in conversation payload.")

    verified_username = (
        current_user.username if (current_user is not None and current_user.is_active) else None
    )
    existing_anon_sid = http_request.cookies.get(ANON_SESSION_COOKIE)
    conversation_id, new_anon_sid = resolve_http_conversation_id(
        requested_cid=request.conversation_id,
        verified_username=verified_username,
        existing_anon_sid=existing_anon_sid,
        mint_if_missing=True,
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

    stateful = request.conversation_id is not None and conversation_id == request.conversation_id
    turns_to_inspect = user_messages[-1:] if stateful else user_messages

    # 1. Inspect each turn; only the final turn may be forwarded, and only if every inspected turn is ALLOW
    last_idx = len(turns_to_inspect) - 1
    firewall_verdict = None
    for idx, user_prompt in enumerate(turns_to_inspect):
        firewall_req = AnalyzePromptRequest(
            prompt=user_prompt,
            conversation_id=conversation_id,
            forward_to_llm=(idx == last_idx),
            llm_provider=request.provider,
            llm_model=request.model,
        )
        firewall_verdict = await firewall_service.analyze_prompt(
            firewall_req,
            db=db,
            authenticated_user=current_user,
        )

        # 2. Enforce strict isolation: If BLOCKED or REVIEW on any turn, never forward or return LLM response
        if firewall_verdict.decision in ("BLOCK", "REVIEW"):
            return ChatResponse(
                firewall=firewall_verdict,
                message=ChatMessage(
                    role="assistant",
                    content=firewall_verdict.blocked_message or "Prompt was blocked by security firewall."
                ),
                blocked=True,
                conversation_id=conversation_id,
            )

    # 3. All inspected turns were ALLOWED; return assistant response from upstream LLM
    return ChatResponse(
        firewall=firewall_verdict,
        message=ChatMessage(
            role="assistant",
            content=firewall_verdict.llm_response or "Prompt verified safe."
        ),
        blocked=False,
        conversation_id=conversation_id,
    )
