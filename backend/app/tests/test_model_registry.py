"""Tests for Module 3 model registry service, single-active partial index, and migration 0003."""

import json
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import app.api.models as models_api
import app.models  # noqa: F401
from app.config import settings
from app.database import Base, _run_sqlite_safe_alembic
from app.models.model_metadata import ModelMetadata
from app.services.model_registry import (
    ModelVersionExists,
    activate_version,
    get_active,
    reconcile_registry,
    register_model,
)


def _make_temp_db(tmp_path: Path, name: str = "registry.db"):
    db_path = tmp_path / name
    eng = create_engine(
        f"sqlite:///{db_path.resolve().as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=eng)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    return db_path, eng, SessionLocal


def _meta(version: str, acc: float = 0.90) -> dict:
    return {
        "model_name": "TFIDF-LogReg-Firewall-Classifier",
        "model_type": "tfidf-logreg",
        "version": version,
        "accuracy": acc,
        "macro_precision": 0.89,
        "macro_recall": 0.88,
        "macro_f1": 0.885,
        "trained_at": "2026-12-19T10:00:00+00:00",
    }


def test_register_model_twice_keeps_only_newest_active(tmp_path):
    _, eng, SessionLocal = _make_temp_db(tmp_path)
    try:
        with SessionLocal() as db:
            r1 = register_model(db, _meta("v1"), "app/ml/artifacts", activate=True)
            r2 = register_model(db, _meta("v2", acc=0.93), "app/ml/artifacts", activate=True)

            rows = db.query(ModelMetadata).order_by(ModelMetadata.id).all()
            assert len(rows) == 2
            assert [(r.version, r.active) for r in rows] == [("v1", False), ("v2", True)]
            assert r1.version == "v1"
            assert r2.precision == 0.89
            assert r2.recall == 0.88
            assert r2.f1_score == 0.885
            assert get_active(db).version == "v2"
    finally:
        eng.dispose()


def test_register_model_duplicate_version_raises_without_changes(tmp_path):
    _, eng, SessionLocal = _make_temp_db(tmp_path)
    try:
        with SessionLocal() as db:
            register_model(db, _meta("dup-v1"), "app/ml/artifacts", activate=True)
            with pytest.raises(ModelVersionExists):
                register_model(db, _meta("dup-v1", acc=0.99), "app/ml/artifacts", activate=True)

            rows = db.query(ModelMetadata).all()
            assert len(rows) == 1
            assert rows[0].version == "dup-v1"
            assert rows[0].accuracy == 0.90
            assert rows[0].active is True
    finally:
        eng.dispose()


def test_raw_insert_second_active_row_raises_integrity_error(tmp_path):
    _, eng, SessionLocal = _make_temp_db(tmp_path)
    try:
        with SessionLocal() as db:
            register_model(db, _meta("raw-v1"), "app/ml/artifacts", activate=True)
            bad = ModelMetadata(
                model_name="bad",
                model_type="tfidf-logreg",
                version="raw-v2",
                artifact_path="app/ml/artifacts",
                active=True,
            )
            db.add(bad)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        eng.dispose()


def test_artifact_path_normalized_relative_to_base_dir(tmp_path):
    _, eng, SessionLocal = _make_temp_db(tmp_path)
    try:
        abs_path = str((settings.BASE_DIR / "app" / "ml" / "artifacts").resolve())
        with SessionLocal() as db:
            rec = register_model(db, _meta("norm-v1"), abs_path, activate=True)
            assert rec.artifact_path == "app/ml/artifacts"
    finally:
        eng.dispose()


def test_reconcile_registry_empty_and_flip_and_idempotent(tmp_path, monkeypatch):
    artifacts_dir = tmp_path / "artifacts"
    artifacts_dir.mkdir()
    meta_file = artifacts_dir / "model_metadata.json"
    meta_file.write_text(json.dumps(_meta("disk-v1", acc=0.91)), encoding="utf-8")

    _, eng, SessionLocal = _make_temp_db(tmp_path)
    try:
        # Point settings.BASE_DIR/APP_DIR? Monkeypatch ARTIFACTS_DIR property on Settings.
        monkeypatch.setattr(type(settings), "ARTIFACTS_DIR", property(lambda self: artifacts_dir))

        # (a) DB empty + artifacts JSON present -> registers & activates it.
        with SessionLocal() as db:
            s1 = reconcile_registry(db)
            assert s1["action"] == "registered_and_activated"
            assert get_active(db).version == "disk-v1"

        # (b) DB has other active model, new JSON version missing from DB -> registers & flips active.
        meta_file.write_text(json.dumps(_meta("disk-v2", acc=0.94)), encoding="utf-8")
        with SessionLocal() as db:
            s2 = reconcile_registry(db)
            assert s2["action"] == "registered_and_activated"
            rows = db.query(ModelMetadata).order_by(ModelMetadata.id).all()
            assert [(r.version, r.active) for r in rows] == [("disk-v1", False), ("disk-v2", True)]

        # (c) Running twice changes nothing.
        with SessionLocal() as db:
            s3 = reconcile_registry(db)
            s4 = reconcile_registry(db)
            assert s3["action"] == "already_synced"
            assert s4["action"] == "already_synced"
            assert db.query(ModelMetadata).count() == 2
            assert get_active(db).version == "disk-v2"

        # Also check activate_version flips back to disk-v1.
        with SessionLocal() as db:
            activate_version(db, "disk-v1")
            assert get_active(db).version == "disk-v1"
            s5 = reconcile_registry(db)
            assert s5["action"] == "activated_existing"
            assert get_active(db).version == "disk-v2"
    finally:
        eng.dispose()


def test_migration_0003_deduplicates_normalizes_and_round_trips(tmp_path):
    db_path = tmp_path / "m0003.db"
    eng = create_engine(
        f"sqlite:///{db_path.resolve().as_posix()}",
        connect_args={"check_same_thread": False},
    )
    try:
        _run_sqlite_safe_alembic(eng, command.upgrade, "0002_integrity")
        with eng.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO model_metadata (
                        model_name, model_type, version, accuracy, precision, recall, f1_score,
                        trained_at, artifact_path, active
                    ) VALUES
                        ('m1', 'tfidf-logreg', 'v1', 0.80, 0.80, 0.80, 0.80, '2026-09-09 00:00:00', 'C:\\Users\\x\\artifacts', 1),
                        ('m2', 'tfidf-logreg', 'v2', 0.85, 0.85, 0.85, 0.85, '2026-09-10 00:00:00', 'app/ml/artifacts', 1),
                        ('m3', 'tfidf-logreg', 'v3', 0.90, 0.90, 0.90, 0.90, '2026-09-11 00:00:00', '/opt/custom_dir', 1)
                    """
                )
            )

        _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        with eng.connect() as conn:
            rows = conn.execute(
                text("SELECT id, version, active, artifact_path FROM model_metadata ORDER BY id")
            ).fetchall()
        assert len(rows) == 3
        assert rows == [
            (1, "v1", 0, "app/ml/artifacts"),
            (2, "v2", 0, "app/ml/artifacts"),
            (3, "v3", 1, "/opt/custom_dir"),
        ]
        insp = inspect(eng)
        assert any(
            idx["name"] == "uq_model_metadata_single_active" and bool(idx["unique"])
            for idx in insp.get_indexes("model_metadata")
        )

        _run_sqlite_safe_alembic(eng, command.downgrade, "0002_integrity")
        insp_down = inspect(eng)
        assert not any(
            idx["name"] == "uq_model_metadata_single_active"
            for idx in insp_down.get_indexes("model_metadata")
        )

        _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        insp_up = inspect(eng)
        assert any(
            idx["name"] == "uq_model_metadata_single_active" and bool(idx["unique"])
            for idx in insp_up.get_indexes("model_metadata")
        )
    finally:
        eng.dispose()


def test_api_retrain_returns_200_then_409_for_duplicate_version(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setattr(models_api, "train_model", lambda: _meta("test-v1", acc=0.92))
    monkeypatch.setattr(models_api.ml_classifier_service, "reload", lambda: None)

    try:
        r1 = client.post("/api/models/retrain", headers=auth_headers)
        assert r1.status_code == 200, r1.text
        assert r1.json()["success"] is True

        active_rows = db_session.query(ModelMetadata).filter(ModelMetadata.active.is_(True)).all()
        assert len(active_rows) == 1
        assert active_rows[0].version == "test-v1"

        r2 = client.post("/api/models/retrain", headers=auth_headers)
        assert r2.status_code == 409, r2.text
    finally:
        db_session.query(ModelMetadata).filter(ModelMetadata.version == "test-v1").delete()
        db_session.commit()
