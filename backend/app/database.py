"""Database engine, declarative base, and session management."""

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from typing import Generator
import logging

from app.config import settings

logger = logging.getLogger(__name__)

# Configure connect_args based on DB dialect
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=settings.DEBUG and settings.DATABASE_URL.startswith("sqlite") and False,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_migrations(target_engine=engine):
    """Idempotently add new rule metadata columns to pre-existing SQLite/SQL databases."""
    inspector = inspect(target_engine)
    if "detection_rules" in inspector.get_table_names():
        existing_cols = {col["name"] for col in inspector.get_columns("detection_rules")}
        alter_stmts = []
        if "calibrated_precision" not in existing_cols:
            alter_stmts.append("ALTER TABLE detection_rules ADD COLUMN calibrated_precision FLOAT")
        if "train_attack_hits" not in existing_cols:
            alter_stmts.append("ALTER TABLE detection_rules ADD COLUMN train_attack_hits INTEGER NOT NULL DEFAULT 0")
        if "train_benign_hits" not in existing_cols:
            alter_stmts.append("ALTER TABLE detection_rules ADD COLUMN train_benign_hits INTEGER NOT NULL DEFAULT 0")
        if alter_stmts:
            with target_engine.begin() as conn:
                for stmt in alter_stmts:
                    conn.execute(text(stmt))


def ensure_session_columns(target_engine=engine):
    """Idempotently add the multi-turn risk columns to a pre-existing prompt_records table."""
    inspector = inspect(target_engine)
    if "prompt_records" not in inspector.get_table_names():
        return
    existing_cols = {col["name"] for col in inspector.get_columns("prompt_records")}
    alter_stmts = []
    if "turn_suspicion" not in existing_cols:
        alter_stmts.append("ALTER TABLE prompt_records ADD COLUMN turn_suspicion FLOAT")
    if "session_risk" not in existing_cols:
        alter_stmts.append("ALTER TABLE prompt_records ADD COLUMN session_risk FLOAT")
    if alter_stmts:
        with target_engine.begin() as conn:
            for stmt in alter_stmts:
                conn.execute(text(stmt))


def init_db():
    """Create tables if they do not already exist."""
    try:
        # Import models so Base has metadata registered
        import app.models  # noqa: F401
        Base.metadata.create_all(bind=engine)
        ensure_schema_migrations(engine)
        ensure_session_columns(engine)
        logger.info("Database schema initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize database schema: {e}")
        raise
