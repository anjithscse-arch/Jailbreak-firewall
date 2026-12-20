"""Database engine, declarative base, and session management."""

import logging
import os
from pathlib import Path
from typing import Generator
from urllib.parse import urlencode
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.config import settings

logger = logging.getLogger(__name__)
_target_logged = False


def resolve_database_url(url: str, base_dir: Path) -> str:
    """Resolve relative SQLite file URLs against base_dir so the DB path does not depend on cwd."""
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return url

    db_path = parsed.database
    if not db_path or db_path == ":memory:":
        return url

    if Path(db_path).is_absolute() or db_path.startswith("/") or os.path.isabs(db_path):
        return url

    resolved = (Path(base_dir) / db_path).resolve().as_posix()
    resolved_url = f"{parsed.drivername}:///{resolved}"
    if parsed.query:
        resolved_url = f"{resolved_url}?{urlencode(parsed.query, doseq=True)}"
    return resolved_url


def format_database_target(url: str) -> str:
    """Format a credential-safe single-line description of the active database target."""
    parsed = make_url(url)
    dialect = parsed.get_backend_name()
    if dialect == "sqlite":
        db_path = parsed.database or ":memory:"
        if db_path != ":memory:":
            db_path = str(Path(db_path).resolve())
        return f"Database target: dialect=sqlite path={db_path}"
    host = parsed.host or ""
    dbname = parsed.database or ""
    return f"Database target: dialect={dialect} host={host} db={dbname}"


RESOLVED_DATABASE_URL = resolve_database_url(settings.DATABASE_URL, settings.BASE_DIR)


def _is_sqlite_memory_url(url: str) -> bool:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return False
    db_path = parsed.database
    if not db_path or db_path == ":memory:":
        return True
    mode = parsed.query.get("mode")
    if isinstance(mode, (list, tuple)):
        return "memory" in mode
    return mode == "memory"


def create_app_engine(url: str, echo: bool = False):
    """Create a SQLAlchemy engine configured for PI_fireWall.

    For SQLite file databases this enables WAL mode, synchronous=NORMAL,
    foreign_keys=ON, busy_timeout=5000, and driver timeout=15s. WAL is skipped
    for :memory: databases. Always back up SQLite files via Python's
    sqlite3.Connection.backup() API rather than raw file copying so -wal/-shm
    sidecar state is included consistently.
    """
    parsed = make_url(url)
    is_sqlite = parsed.get_backend_name() == "sqlite"
    is_memory = _is_sqlite_memory_url(url)

    connect_args = {}
    if is_sqlite:
        connect_args = {"check_same_thread": False, "timeout": 15}

    eng = create_engine(
        url,
        connect_args=connect_args,
        echo=echo,
        pool_pre_ping=True,
    )

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return eng


engine = create_app_engine(RESOLVED_DATABASE_URL)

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
    # legacy: remove after all deployments are stamped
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
    # legacy: remove after all deployments are stamped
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


def build_alembic_config():
    """Build a cwd-independent Alembic Config pointing at backend/migrations."""
    from alembic.config import Config

    cfg = Config(str(settings.BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(settings.BASE_DIR / "migrations"))
    cfg.attributes["skip_logging_config"] = True
    return cfg


def _run_sqlite_safe_alembic(target_engine, fn, *args):
    """Run an Alembic command with SQLite foreign_keys disabled outside the transaction, then verify FKs."""
    cfg = build_alembic_config()
    is_sqlite = target_engine.dialect.name == "sqlite"
    with target_engine.connect() as conn:
        if is_sqlite:
            # SQLite ignores PRAGMA foreign_keys inside an active transaction.
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            conn.commit()
        try:
            cfg.attributes["connection"] = conn
            fn(cfg, *args)
            if conn.in_transaction():
                conn.commit()
        finally:
            if is_sqlite:
                if conn.in_transaction():
                    conn.rollback()
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
                conn.commit()

        if is_sqlite:
            fk_issues = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
            if fk_issues:
                raise RuntimeError(f"SQLite foreign_key_check failed after migration: {fk_issues}")


def init_db(target_engine=engine):
    """Initialize or upgrade the database schema using Alembic migrations.

    Legacy pre-Alembic databases (app tables present, no alembic_version table) are
    upgraded via the legacy ALTER helpers and stamped at 0001_baseline, then upgraded to head.
    """
    from alembic import command

    global _target_logged
    if target_engine is engine and not _target_logged:
        logger.info(format_database_target(RESOLVED_DATABASE_URL))
        _target_logged = True

    try:
        # Import models so Base.metadata has all app tables registered.
        import app.models  # noqa: F401

        inspector = inspect(target_engine)
        existing_tables = set(inspector.get_table_names())
        app_tables = set(Base.metadata.tables.keys())

        if (existing_tables & app_tables) and "alembic_version" not in existing_tables:
            ensure_schema_migrations(target_engine)
            ensure_session_columns(target_engine)
            _run_sqlite_safe_alembic(target_engine, command.stamp, "0001_baseline")
            logger.info("Adopted legacy database: ensured legacy columns and stamped 0001_baseline.")
            _run_sqlite_safe_alembic(target_engine, command.upgrade, "head")
        else:
            _run_sqlite_safe_alembic(target_engine, command.upgrade, "head")
            logger.info("Database schema initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize database schema: {e}")
        raise


def shutdown_database(target_engine=engine) -> None:
    """Checkpoint WAL for SQLite file databases and dispose the engine connection pool."""
    try:
        url_str = str(target_engine.url)
        is_sqlite = target_engine.dialect.name == "sqlite"
        is_memory = _is_sqlite_memory_url(url_str)
        if is_sqlite and not is_memory:
            with target_engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
                if conn.in_transaction():
                    conn.commit()
            target_engine.dispose()
            logger.info("Database shutdown complete: WAL checkpointed and engine disposed.")
        else:
            target_engine.dispose()
            logger.info("Database shutdown complete: engine disposed.")
    except Exception as exc:
        logger.warning("Database shutdown encountered error: %s", exc)
