"""Model lifecycle and metadata API router."""

import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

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


from app.services.continuous_learning_service import continuous_learning_service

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


@router.post("/learn-new-attacks", summary="Continuous Learning Loop: Retrain model on newly logged attacks")
async def learn_new_attacks(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    """Adaptive feedback loop: retrain ML classifier on captured attacks from Security Database."""
    meta = continuous_learning_service.retrain_from_security_database(db=db)
    return ApiResponse(
        success=True,
        message="Continuous Learning Loop completed: Model retrained on newly captured attacks!",
        data=meta,
    )

