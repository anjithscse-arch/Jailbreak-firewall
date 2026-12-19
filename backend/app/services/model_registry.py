"""Model registry service enforcing single-active version and normalized artifact paths."""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.model_metadata import ModelMetadata

logger = logging.getLogger(__name__)


class ModelVersionExists(Exception):
    """Raised when attempting to register a model version that already exists."""


def _normalize_artifact_path(artifact_path: str | Path) -> str:
    """Normalize an artifact path to a relative POSIX path under backend/ when possible."""
    raw = str(artifact_path).strip()
    if not raw:
        raise ValueError("artifact_path must not be empty.")

    base_dir = settings.BASE_DIR.resolve()
    candidate = Path(raw)
    if candidate.is_absolute():
        try:
            return candidate.resolve().relative_to(base_dir).as_posix()
        except ValueError:
            return raw.replace("\\", "/").rstrip("/") or "/"

    return raw.replace("\\", "/").rstrip("/")


def _parse_trained_at(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _enforce_single_active(db: Session) -> int:
    """If multiple rows have active=True, keep only the highest-id row active."""
    active_rows = (
        db.query(ModelMetadata)
        .filter(ModelMetadata.active.is_(True))
        .order_by(ModelMetadata.id.desc())
        .all()
    )
    if len(active_rows) <= 1:
        return 0

    deactivated = 0
    try:
        for row in active_rows[1:]:
            row.active = False
            deactivated += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    return deactivated


def register_model(
    db: Session,
    metadata: dict,
    artifact_path: str,
    activate: bool = True,
) -> ModelMetadata:
    """Register a new model version in the database, optionally activating it atomically."""
    version = metadata.get("version")
    if not version or not str(version).strip():
        raise ValueError("Model metadata must include a non-empty 'version'.")
    version = str(version).strip()

    if db.query(ModelMetadata).filter(ModelMetadata.version == version).first() is not None:
        raise ModelVersionExists(f"Model version '{version}' already exists in registry.")

    norm_path = _normalize_artifact_path(artifact_path)

    record = ModelMetadata(
        model_name=metadata.get("model_name", "TFIDF-LogReg-Firewall-Classifier"),
        model_type=metadata.get("model_type", "tfidf-logreg"),
        version=version,
        accuracy=metadata.get("accuracy"),
        precision=metadata.get("macro_precision"),
        recall=metadata.get("macro_recall"),
        f1_score=metadata.get("macro_f1"),
        trained_at=_parse_trained_at(metadata.get("trained_at")),
        artifact_path=norm_path,
        active=bool(activate),
    )

    try:
        if activate:
            db.query(ModelMetadata).filter(ModelMetadata.active.is_(True)).update(
                {ModelMetadata.active: False},
                synchronize_session="fetch",
            )
            db.flush()
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        raise


def activate_version(db: Session, version: str) -> ModelMetadata:
    """Set exactly the specified model version active and all others inactive."""
    target = db.query(ModelMetadata).filter(ModelMetadata.version == version).first()
    if target is None:
        raise LookupError(f"Model version '{version}' not found in registry.")

    try:
        db.query(ModelMetadata).filter(
            ModelMetadata.id != target.id,
            ModelMetadata.active.is_(True),
        ).update({ModelMetadata.active: False}, synchronize_session="fetch")
        db.flush()
        target.active = True
        db.commit()
        db.refresh(target)
        return target
    except Exception:
        db.rollback()
        raise


def get_active(db: Session) -> Optional[ModelMetadata]:
    """Return the currently active ModelMetadata row, or None if none is active."""
    return (
        db.query(ModelMetadata)
        .filter(ModelMetadata.active.is_(True))
        .order_by(ModelMetadata.id.desc())
        .first()
    )


def reconcile_registry(db: Session) -> Dict[str, Any]:
    """Ensure model_metadata matches the artifact metadata JSON on disk (idempotent)."""
    meta_json = settings.ARTIFACTS_DIR / "model_metadata.json"
    if not meta_json.exists():
        deactivated = _enforce_single_active(db)
        action = "enforced_single_active" if deactivated else "missing_artifacts_noop"
        summary = {
            "action": action,
            "version": None,
            "deactivated_duplicates": deactivated,
            "artifacts_present": False,
        }
        logger.info(
            "Model registry reconcile: action=%s version=None deactivated_duplicates=%d",
            action,
            deactivated,
        )
        return summary

    with open(meta_json, "r", encoding="utf-8") as f:
        metadata = json.load(f)

    version = str(metadata.get("version", "")).strip()
    existing = db.query(ModelMetadata).filter(ModelMetadata.version == version).first()
    deactivated = 0

    if existing is None:
        register_model(db, metadata, artifact_path=str(settings.ARTIFACTS_DIR), activate=True)
        action = "registered_and_activated"
    elif not existing.active:
        activate_version(db, version)
        action = "activated_existing"
    else:
        deactivated = _enforce_single_active(db)
        action = "enforced_single_active" if deactivated else "already_synced"

    summary = {
        "action": action,
        "version": version,
        "deactivated_duplicates": deactivated,
        "artifacts_present": True,
    }
    logger.info(
        "Model registry reconcile: action=%s version=%s deactivated_duplicates=%d",
        action,
        version,
        deactivated,
    )
    return summary
