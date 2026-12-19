"""Complete database initialization, admin seeding, and model readiness script."""

import json
import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.database import init_db, SessionLocal
from app.models.user import User
from app.models.dataset_record import DatasetRecord
from app.core.security import hash_password, verify_password
from app.core.startup_checks import validate_admin_password_bytes
from app.seed.seed_rules import seed_rules
from app.seed.seed_dataset import save_seed_datasets
from app.services.model_registry import reconcile_registry
from app.ml.train import train_model
from app.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def seed_admin(db: Session):
    """Ensure administrator account exists without overwriting existing passwords."""
    username = settings.ADMIN_USERNAME
    admin = db.query(User).filter(User.username == username).first()
    if admin:
        logger.info("Administrator account already present.")
        return

    if settings.ADMIN_PASSWORD:
        pw_error = validate_admin_password_bytes(settings.ADMIN_PASSWORD)
        if pw_error:
            raise ValueError(pw_error)
        password = settings.ADMIN_PASSWORD
    elif not settings.is_production:
        logger.warning("default dev admin password in use")
        password = "admin123"
    else:
        raise RuntimeError("ADMIN_PASSWORD must be set in production.")

    hashed = hash_password(password)
    admin = User(
        username=username,
        password_hash=hashed,
        role="admin",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(admin)
    db.commit()
    logger.info("Created administrator account ('%s').", username)


def check_default_admin_password(db: Session):
    """Verify the configured admin account is not still using the default dev password."""
    admin = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    if not admin:
        return
    if verify_password("admin123", admin.password_hash):
        if settings.is_production:
            raise RuntimeError("default admin password still in use")
        logger.warning(
            "default admin password still in use for account '%s' (development mode)",
            settings.ADMIN_USERNAME,
        )


def seed_datasets_record(db: Session):
    """Ensure starter prompt dataset is registered."""
    dataset_rec = db.query(DatasetRecord).filter(DatasetRecord.name == "starter_dataset").first()
    if not dataset_rec:
        paths = save_seed_datasets()
        rec = DatasetRecord(
            name="starter_dataset",
            filename="prompts.csv",
            row_count=650,
            class_distribution=json.dumps({"ATTACK": 550, "BENIGN": 100}),
            validation_status="VALID",
            created_at=datetime.now(timezone.utc),
        )
        db.add(rec)
        db.commit()
        logger.info("Registered starter dataset catalog record.")


def seed_model_metadata(db: Session):
    """Ensure model registry matches the active ML artifact metadata on disk."""
    meta_json = settings.ARTIFACTS_DIR / "model_metadata.json"

    if not meta_json.exists():
        logger.info("Training initial ML model artifact...")
        train_model()

    reconcile_registry(db)


def seed_all(run_init: bool = True):
    """Execute complete end-to-end database initialization."""
    if run_init:
        init_db()
    db: Session = SessionLocal()
    try:
        seed_admin(db)
        seed_rules(db)
        seed_datasets_record(db)
        seed_model_metadata(db)
        logger.info("Seed sequence completed successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()
