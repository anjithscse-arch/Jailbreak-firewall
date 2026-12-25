"""Test configuration and fixtures for pytest."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

# Ensure the global app engine never touches live backend/firewall.db during tests.
_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="pi_firewall_pytest_"))
_TEST_DB_FILE = _TEST_DB_DIR / "test_app.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.resolve().as_posix()}"

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

# Isolate tests from developer/local values in the repo-root .env file.
import app.config as _app_config

_clean_settings = _app_config.Settings(_env_file=None)
_app_config.settings.__dict__.update(_clean_settings.__dict__)
_app_config.settings.__pydantic_fields_set__.clear()
_app_config.settings.__pydantic_fields_set__.update(_clean_settings.__pydantic_fields_set__)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # Ensure all model classes are registered with Base.metadata
from app.database import Base, engine as app_engine, get_db
from app.main import app
from app.core.security import hash_password, create_access_token
from app.models.user import User
from app.seed.seed_rules import seed_rules

# Shared in-memory SQLite database across all test threads
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(test_engine, "connect")
def _set_test_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    # Seed test admin
    admin = User(
        username="admin_tester",
        password_hash=hash_password("admin123"),
        role="admin",
        is_active=True
    )
    db.add(admin)
    db.commit()
    seed_rules(db)
    db.close()
    yield
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()
    app_engine.dispose()
    shutil.rmtree(_TEST_DB_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    from app.core.rate_limit import rate_limiter

    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def admin_token():
    return create_access_token(data={"sub": "admin_tester", "role": "admin"})


@pytest.fixture
def auth_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}
