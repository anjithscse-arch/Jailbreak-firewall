"""Tests for Module 7 startup security checks, admin password handling, and single seeding path."""

import logging
import secrets
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

import app.main as main_module
import app.seed.seed_database as seed_module
from app.config import settings
from app.core.security import verify_password
from app.core.startup_checks import validate_security_settings
from app.database import Base, create_app_engine
from app.models.rule import DetectionRule
from app.models.user import User
from app.seed.seed_database import check_default_admin_password, seed_admin, seed_all
from app.seed.set_admin_password import set_admin_password


def _cfg(**overrides):
    data = {
        "ENVIRONMENT": "production",
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "ADMIN_PASSWORD": secrets.token_urlsafe(18),
        "DEBUG": False,
    }
    data.update(overrides)
    data["is_production"] = data["ENVIRONMENT"].strip().lower() in {"production", "prod"}
    return SimpleNamespace(**data)


def _make_temp_db(tmp_path: Path, name: str = "sec.db"):
    db_path = tmp_path / name
    eng = create_app_engine(f"sqlite:///{db_path.resolve().as_posix()}")
    Base.metadata.create_all(bind=eng)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    return db_path, eng, LocalSession


def test_validate_security_settings_matrix():
    placeholder = "change-this-super-secret-key-in-production-minimum-32-chars-entropy"
    short_secret = "too-short-secret-value"
    pw_73 = "a" * 73
    pw_11 = "a" * 11

    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=placeholder))
    assert any("placeholder" in e.lower() for e in errors)
    assert all(placeholder not in m for m in errors + warnings)

    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=short_secret))
    assert any("32" in e for e in errors)
    assert all(short_secret not in m for m in errors + warnings)

    errors, warnings = validate_security_settings(_cfg())
    assert errors == []
    assert warnings == []

    errors, warnings = validate_security_settings(
        _cfg(ENVIRONMENT="development", JWT_SECRET_KEY=placeholder, ADMIN_PASSWORD="", DEBUG=True)
    )
    assert errors == []
    assert any("placeholder" in w.lower() for w in warnings)
    assert all(placeholder not in m for m in errors + warnings)

    errors, _ = validate_security_settings(_cfg(ADMIN_PASSWORD=pw_73))
    assert any("72" in e for e in errors)
    assert all(pw_73 not in e for e in errors)

    errors, _ = validate_security_settings(_cfg(ENVIRONMENT="development", ADMIN_PASSWORD=pw_11))
    assert any("12" in e for e in errors)
    assert all(pw_11 not in e for e in errors)


def test_seed_admin_dev_default_custom_password_and_no_overwrite(tmp_path, monkeypatch, caplog):
    _, eng, LocalSession = _make_temp_db(tmp_path)
    try:
        # 1. Dev mode with empty ADMIN_PASSWORD uses dev default and logs warning.
        monkeypatch.setattr(settings, "ENVIRONMENT", "development")
        monkeypatch.setattr(settings, "ADMIN_USERNAME", "admin")
        monkeypatch.setattr(settings, "ADMIN_PASSWORD", "")
        with caplog.at_level(logging.WARNING), LocalSession() as db:
            seed_admin(db)
            admin = db.query(User).filter_by(username="admin").one()
            assert verify_password("admin123", admin.password_hash)
            assert any("default dev admin password in use" in r.message for r in caplog.records)

        # 2. Existing admin must NOT be overwritten even if ADMIN_PASSWORD is now set.
        new_pw = secrets.token_urlsafe(18)
        monkeypatch.setattr(settings, "ADMIN_PASSWORD", new_pw)
        with LocalSession() as db:
            seed_admin(db)
            admin = db.query(User).filter_by(username="admin").one()
            assert verify_password("admin123", admin.password_hash)
            assert not verify_password(new_pw, admin.password_hash)

        # 3. Fresh admin with ADMIN_PASSWORD set verifies custom password, not admin123.
        custom_user = "sec_admin"
        monkeypatch.setattr(settings, "ADMIN_USERNAME", custom_user)
        with LocalSession() as db:
            seed_admin(db)
            sec_admin = db.query(User).filter_by(username=custom_user).one()
            assert verify_password(new_pw, sec_admin.password_hash)
            assert not verify_password("admin123", sec_admin.password_hash)
    finally:
        eng.dispose()


def test_check_default_admin_password_raises_in_prod_only(tmp_path, monkeypatch):
    _, eng, LocalSession = _make_temp_db(tmp_path)
    try:
        monkeypatch.setattr(settings, "ENVIRONMENT", "development")
        monkeypatch.setattr(settings, "ADMIN_USERNAME", "admin")
        monkeypatch.setattr(settings, "ADMIN_PASSWORD", "")
        with LocalSession() as db:
            seed_admin(db)
            check_default_admin_password(db)  # warns only in development

        monkeypatch.setattr(settings, "ENVIRONMENT", "production")
        with LocalSession() as db:
            with pytest.raises(RuntimeError, match="default admin password still in use"):
                check_default_admin_password(db)
    finally:
        eng.dispose()


def test_set_admin_password_updates_hash(tmp_path, monkeypatch):
    _, eng, LocalSession = _make_temp_db(tmp_path)
    try:
        monkeypatch.setattr(settings, "ENVIRONMENT", "development")
        monkeypatch.setattr(settings, "ADMIN_USERNAME", "admin")
        monkeypatch.setattr(settings, "ADMIN_PASSWORD", "")
        with LocalSession() as db:
            seed_admin(db)
            rotated = secrets.token_urlsafe(18)
            set_admin_password(db, "admin", rotated)
            admin = db.query(User).filter_by(username="admin").one()
            assert verify_password(rotated, admin.password_hash)
            assert not verify_password("admin123", admin.password_hash)
    finally:
        eng.dispose()


def test_seed_all_run_init_false_does_not_call_init_db(monkeypatch):
    calls = []
    monkeypatch.setattr(seed_module, "init_db", lambda: calls.append("init_db"))
    monkeypatch.setattr(seed_module, "seed_admin", lambda db: None)
    monkeypatch.setattr(seed_module, "seed_rules", lambda db: None)
    monkeypatch.setattr(seed_module, "seed_datasets_record", lambda db: None)
    monkeypatch.setattr(seed_module, "seed_model_metadata", lambda db: None)

    seed_all(run_init=False)
    assert calls == []


def test_lifespan_refuses_prod_placeholder_jwt(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(
        settings,
        "JWT_SECRET_KEY",
        "change-this-super-secret-key-in-production-minimum-32-chars-entropy",
    )
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", secrets.token_urlsafe(18))

    with pytest.raises(RuntimeError, match="Startup security validation failed"):
        with TestClient(main_module.app):
            pass


def test_lifespan_seed_on_startup_false_migrates_without_seeding(tmp_path, monkeypatch):
    db_path = tmp_path / "no_seed.db"
    eng = create_app_engine(f"sqlite:///{db_path.resolve().as_posix()}")
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    from app.database import init_db as real_init_db

    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "SEED_ON_STARTUP", False)
    monkeypatch.setattr(main_module, "init_db", lambda: real_init_db(target_engine=eng))
    monkeypatch.setattr(main_module, "SessionLocal", LocalSession)
    monkeypatch.setattr(seed_module, "SessionLocal", LocalSession)

    try:
        with TestClient(main_module.app):
            pass

        tables = set(inspect(eng).get_table_names())
        assert "alembic_version" in tables
        assert "users" in tables
        with LocalSession() as db:
            assert db.query(User).count() == 0
            assert db.query(DetectionRule).count() == 0
    finally:
        eng.dispose()


def test_lifespan_raises_when_init_db_fails(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "SEED_ON_STARTUP", False)

    def _boom():
        raise RuntimeError("simulated db failure")

    monkeypatch.setattr(main_module, "init_db", _boom)
    with pytest.raises(RuntimeError, match="simulated db failure"):
        with TestClient(main_module.app):
            pass


def _read_env_example_jwt() -> str:
    env_example = settings.BASE_DIR.parent / ".env.example"
    for line in env_example.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("JWT_SECRET_KEY="):
            return stripped.split("=", 1)[1].strip().strip('"').strip("'")
    raise AssertionError("JWT_SECRET_KEY not found in .env.example")


def test_robust_placeholder_and_weak_jwt_detection():
    env_example_jwt = _read_env_example_jwt()
    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=env_example_jwt))
    assert any("placeholder" in e.lower() for e in errors)
    assert all(env_example_jwt not in m for m in errors + warnings)

    replace_long = "REPLACE_WITH_ANYTHING_LONG_ENOUGH_TO_PASS_32"
    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=replace_long))
    assert any("placeholder" in e.lower() for e in errors)
    assert all(replace_long not in m for m in errors + warnings)

    for variant in ("contains-your-secret-value-long-enough-1234", "PleaseChangeMeNowLongEnough1234567890", "change-this-custom-long-value-1234567890"):
        errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=variant))
        assert any("placeholder" in e.lower() for e in errors), variant
        assert all(variant not in m for m in errors + warnings)

    weak_low_entropy = "ab" * 20
    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=weak_low_entropy))
    assert any("unique characters" in e.lower() for e in errors)
    assert all(weak_low_entropy not in m for m in errors + warnings)

    errors, warnings = validate_security_settings(
        _cfg(ENVIRONMENT="development", JWT_SECRET_KEY=weak_low_entropy, ADMIN_PASSWORD="")
    )
    assert errors == []
    assert any("unique characters" in w.lower() for w in warnings)
    assert all(weak_low_entropy not in m for m in errors + warnings)

    strong = secrets.token_urlsafe(48)
    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=strong))
    assert errors == []
    assert warnings == []


def test_env_example_jwt_is_always_flagged_as_placeholder():
    env_example_jwt = _read_env_example_jwt()
    errors, warnings = validate_security_settings(_cfg(JWT_SECRET_KEY=env_example_jwt))
    assert any("placeholder" in e.lower() for e in errors)
    assert all(env_example_jwt not in m for m in errors + warnings)

