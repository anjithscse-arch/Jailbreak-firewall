"""Alembic migration environment for PI_fireWall.

Always resolves the target database URL from app.database.RESOLVED_DATABASE_URL
(never from alembic.ini) and never logs database credentials.
"""

from logging.config import fileConfig
from pathlib import Path
import sys

from alembic import context
from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, RESOLVED_DATABASE_URL, format_database_target  # noqa: E402
import app.models  # noqa: F401, E402

config = context.config

if config.config_file_name is not None and not config.attributes.get("skip_logging_config", False):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _get_url() -> str:
    """Return the active resolved database URL from application configuration."""
    return RESOLVED_DATABASE_URL


def _is_sqlite(url: str) -> bool:
    return make_url(url).get_backend_name() == "sqlite"


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without creating a live DB connection."""
    url = _get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=_is_sqlite(url),
    )

    with context.begin_transaction():
        context.run_migrations()


def _run_on_connection(connection, manage_fk_pragma: bool) -> None:
    is_sqlite = connection.dialect.name == "sqlite"
    if is_sqlite and manage_fk_pragma:
        # SQLite ignores PRAGMA foreign_keys inside an active transaction.
        if connection.in_transaction():
            connection.commit()
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()

    try:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=is_sqlite,
        )
        with context.begin_transaction():
            context.run_migrations()
        if manage_fk_pragma and connection.in_transaction():
            connection.commit()
    finally:
        if is_sqlite and manage_fk_pragma:
            if connection.in_transaction():
                connection.rollback()
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()

    if is_sqlite and manage_fk_pragma:
        fk_issues = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
        if fk_issues:
            raise RuntimeError(f"SQLite foreign_key_check failed after migration: {fk_issues}")


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using a supplied connection or RESOLVED_DATABASE_URL."""
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        # Caller (_run_sqlite_safe_alembic) already manages PRAGMA foreign_keys and foreign_key_check.
        _run_on_connection(supplied_connection, manage_fk_pragma=False)
        return

    url = _get_url()
    is_sqlite = _is_sqlite(url)
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    connectable = create_engine(
        url,
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    try:
        with connectable.connect() as connection:
            _run_on_connection(connection, manage_fk_pragma=True)
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
