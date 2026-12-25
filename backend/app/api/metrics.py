"""Metrics and benchmark evaluation API router."""

from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.database import get_db
from app.models.user import User
from app.dependencies import get_admin_user
from app.schemas.metrics import (
    MetricsSummaryResponse,
    TimelinePoint,
    CategoryDistributionItem,
    EvaluationResultResponse,
    EvaluateRequest,
)
from app.schemas.common import ApiResponse
from app.services.metrics_service import metrics_service

router = APIRouter(prefix="/api/metrics", tags=["Metrics & Evaluation"])


@router.get("/summary", response_model=ApiResponse[MetricsSummaryResponse], summary="Firewall summary metrics")
async def get_summary(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Return executive KPI counters and model performance summaries."""
    summary = metrics_service.get_summary(db)
    return ApiResponse(success=True, data=MetricsSummaryResponse(**summary))


@router.get("/timeline", response_model=ApiResponse[List[TimelinePoint]], summary="Request traffic timeline")
async def get_timeline(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Return hourly request traffic metrics for visual plotting."""
    timeline = metrics_service.get_timeline(db)
    return ApiResponse(success=True, data=[TimelinePoint(**t) for t in timeline])


@router.get("/categories", response_model=ApiResponse[List[CategoryDistributionItem]], summary="Threat category distribution")
async def get_categories(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Return attack category breakdown for pie / bar charts."""
    dist = metrics_service.get_categories(db)
    return ApiResponse(success=True, data=[CategoryDistributionItem(**d) for d in dist])


@router.post("/evaluate", response_model=ApiResponse[EvaluationResultResponse], summary="Run comparative evaluation")
async def trigger_evaluation(
    req: EvaluateRequest = EvaluateRequest(),
    admin: User = Depends(get_admin_user),
):
    """Run empirical benchmark comparing Rule-Only, ML-Only, and Combined Two-Layer Firewall (admin only)."""
    result = await run_in_threadpool(metrics_service.run_evaluation)
    return ApiResponse(
        success=True,
        message="Evaluation benchmark completed successfully",
        data=EvaluationResultResponse(**result)
    )
