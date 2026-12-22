"""Model lifecycle and metadata API router."""

import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.database import get_db
from app.models.model_metadata import ModelMetadata
from app.models.user import User
from app.dependencies import get_admin_user
from app.schemas.common import ApiResponse
from app.schemas.models import ModelMetadataResponse
from app.services.ml_classifier_service import ml_classifier_service
from app.services.model_registry import ModelVersionExists, register_model
from app.ml.train import train_model

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/models", tags=["Model Lifecycle"])


@router.get("", response_model=ApiResponse[List[ModelMetadataResponse]], summary="List model versions")
async def list_models(db: Session = Depends(get_db)):
    """List trained classifier iterations and accuracy metrics."""
    models = db.query(ModelMetadata).order_by(ModelMetadata.id.desc()).all()
    return ApiResponse(success=True, data=models)


@router.get("/active", summary="Get active model details")
async def get_active_model(db: Session = Depends(get_db)):
    """Retrieve metadata of the currently running Layer 2 ML model."""
    meta = ml_classifier_service.get_metadata()
    return ApiResponse(success=True, data=meta)


@router.post("/retrain", summary="Trigger model retraining")
async def retrain_active_model(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Trigger training pipeline on latest dataset and update active model weights."""
    metadata = train_model()

    # Register in database before reloading the serving model.
    try:
        register_model(
            db,
            metadata,
            artifact_path=str(settings.ARTIFACTS_DIR),
            activate=True,
        )
    except ModelVersionExists as exc:
        logger.warning(
            "Model artifacts on disk were rewritten, but version '%s' already exists in registry: %s",
            metadata.get("version"),
            exc,
        )
        raise HTTPException(
            status_code=409,
            detail=f"Model version '{metadata.get('version')}' already exists in registry (artifacts on disk were rewritten).",
        ) from exc
    except Exception as exc:
        logger.error(
            "Model artifacts on disk were rewritten, but database registration failed: %s",
            exc,
        )
        raise HTTPException(
            status_code=500,
            detail=f"Model training completed and artifacts on disk were rewritten, but registry registration failed: {exc}",
        ) from exc

    ml_classifier_service.reload()

    return ApiResponse(
        success=True,
        message="Model retrained and reloaded successfully",
        data=metadata,
    )


from app.services.continuous_learning_service import (
    ContinuousLearningBusy,
    continuous_learning_service,
    validate_version_name,
)

@router.post("/learn-new-attacks", summary="Continuous Learning Loop: Retrain model on newly logged attacks")
async def learn_new_attacks(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Adaptive feedback loop: retrain ML classifier on eligible logged samples with quality gating."""
    try:
        meta = await run_in_threadpool(
            continuous_learning_service.retrain_from_security_database,
            db,
        )
    except ContinuousLearningBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if meta.get("promoted"):
        msg = "Continuous Learning Loop completed: candidate model passed gate and was promoted."
    else:
        msg = f"Continuous Learning Loop completed: candidate model was not promoted ({meta.get('reason')})."
    return ApiResponse(success=True, message=msg, data=meta)


@router.post("/rollback/{version}", summary="Rollback serving ML model to a previous archived version")
async def rollback_model_version(
    version: str,
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Restore serving artifacts from an archived version, activate in registry, and reload."""
    try:
        validate_version_name(version)
        result = await run_in_threadpool(continuous_learning_service.rollback_to, db, version)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (FileNotFoundError, LookupError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ApiResponse(
        success=True,
        message=f"Rolled back serving model to '{version}'.",
        data=result,
    )

