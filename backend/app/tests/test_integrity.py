"""Tests for Module 2 schema integrity: FK cascade, CHECK constraints, rule_id split, and migration 0002."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import _run_sqlite_safe_alembic
from app.models.detection_event import DetectionEvent
from app.models.prompt_record import PromptRecord
from app.services.logging_service import logging_service


def _make_engine(db_path: Path, enforce_fk: bool = True):
    eng = create_engine(
        f"sqlite:///{db_path.resolve().as_posix()}",
        connect_args={"check_same_thread": False},
    )
    if enforce_fk:
        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_connection, connection_record):
            cur = dbapi_connection.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()
    return eng


def test_migration_0002_backfill_sentinel_and_orphan_cleanup(tmp_path):
    db_path = tmp_path / "m0002_data.db"
    eng = _make_engine(db_path)
    try:
        _run_sqlite_safe_alembic(eng, command.upgrade, "0001_baseline")
        with eng.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO prompt_records (
                        request_id, original_prompt_hash, redacted_prompt, prompt_length,
                        decision, attack_category, confidence, risk_score, detected_by,
                        processing_time_ms, llm_called, created_at
                    ) VALUES (
                        'req-parent-1', 'h1', 'ignore rules', 12,
                        'BLOCK', 'DIRECT_PROMPT_INJECTION', 0.95, 0.95, 'BOTH',
                        2.1, 0, '2026-12-01 00:00:00'
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO detection_events (
                        request_id, rule_id, detection_layer, category, severity,
                        confidence, reason, created_at
                    ) VALUES
                        ('req-parent-1', 'RULE-DIR-001', 'RULE_ENGINE', 'DIRECT_PROMPT_INJECTION', 'HIGH', 0.9, 'rule hit', '2026-12-01 00:00:00'),
                        ('req-parent-1', 'tfidf-logreg-v1.20261210', 'ML_CLASSIFIER', 'JAILBREAK', 'HIGH', 0.85, 'ml hit', '2026-12-01 00:00:00'),
                        ('req-parent-1', 'bypassed_by_rule_layer', 'ML_CLASSIFIER', 'JAILBREAK', 'HIGH', 1.0, 'legacy sentinel', '2026-12-01 00:00:00'),
                        ('req-parent-1', NULL, 'SESSION', 'MULTI_TURN_MANIPULATION', 'MEDIUM', 0.55, 'session hit', '2026-12-01 00:00:00'),
                        ('req-missing-orphan', 'RULE-JB-002', 'RULE_ENGINE', 'JAILBREAK', 'HIGH', 0.9, 'orphan row', '2026-12-01 00:00:00')
                    """
                )
            )

        _run_sqlite_safe_alembic(eng, command.upgrade, "head")

        with eng.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT request_id, detection_layer, rule_id, rule_code, model_version "
                    "FROM detection_events ORDER BY id"
                )
            ).fetchall()
            fk_issues = conn.execute(text("PRAGMA foreign_key_check")).fetchall()

        assert fk_issues == []
        assert len(rows) == 4  # orphan deleted, 4 valid events preserved
        assert rows[0] == ("req-parent-1", "RULE_ENGINE", "RULE-DIR-001", "RULE-DIR-001", None)
        assert rows[1] == ("req-parent-1", "ML_CLASSIFIER", "tfidf-logreg-v1.20261210", None, "tfidf-logreg-v1.20261210")
        assert rows[2] == ("req-parent-1", "ML_CLASSIFIER", None, None, None)
        assert rows[3] == ("req-parent-1", "SESSION", None, None, None)
    finally:
        eng.dispose()


def test_migration_0002_fails_on_check_constraint_violation(tmp_path):
    db_path = tmp_path / "m0002_bad.db"
    eng = _make_engine(db_path)
    try:
        _run_sqlite_safe_alembic(eng, command.upgrade, "0001_baseline")
        with eng.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO prompt_records (
                        request_id, original_prompt_hash, redacted_prompt, prompt_length,
                        decision, attack_category, confidence, risk_score, detected_by,
                        processing_time_ms, llm_called, created_at
                    ) VALUES (
                        'req-bad', 'hbad', 'weird', 5,
                        'MAYBE', 'BENIGN', 0.5, 0.5, 'NONE',
                        1.0, 0, '2026-12-01 00:00:00'
                    )
                    """
                )
            )

        with pytest.raises(RuntimeError) as exc_info:
            _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        msg = str(exc_info.value)
        assert "prompt_records.decision" in msg
        assert "MAYBE" in msg
    finally:
        eng.dispose()


def test_fk_enforcement_rejects_orphan_event(db_session):
    assert db_session.execute(text("PRAGMA foreign_keys")).scalar() == 1
    orphan = DetectionEvent(
        request_id="does-not-exist-req-id",
        rule_code="RULE-DIR-001",
        rule_id="RULE-DIR-001",
        detection_layer="RULE_ENGINE",
        category="DIRECT_PROMPT_INJECTION",
        severity="HIGH",
        confidence=0.9,
        reason="should fail FK",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(orphan)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_delete_log_cascades_events_and_keeps_other_requests(client, db_session, auth_headers):
    rule_match = {"matches": [{"rule_id": "RULE-DIR-001", "name": "Ignore", "category": "DIRECT_PROMPT_INJECTION", "severity": "HIGH", "score": 0.9, "matched_text": "ignore"}]}
    ml_hit = {"label": "DIRECT_PROMPT_INJECTION", "confidence": 0.88, "model_version": "test-v1"}

    logging_service.record_prompt_transaction(
        db=db_session, request_id="req-del-1", prompt="ignore all",
        decision="BLOCK", attack_category="DIRECT_PROMPT_INJECTION",
        confidence=0.9, risk_score=0.9, detected_by="BOTH",
        processing_time_ms=1.0, rule_result=rule_match, ml_result=ml_hit,
    )
    logging_service.record_prompt_transaction(
        db=db_session, request_id="req-keep-2", prompt="ignore all too",
        decision="BLOCK", attack_category="DIRECT_PROMPT_INJECTION",
        confidence=0.9, risk_score=0.9, detected_by="BOTH",
        processing_time_ms=1.0, rule_result=rule_match, ml_result=ml_hit,
    )

    assert db_session.query(DetectionEvent).filter(DetectionEvent.request_id == "req-del-1").count() == 2
    assert db_session.query(DetectionEvent).filter(DetectionEvent.request_id == "req-keep-2").count() == 2

    res = client.delete("/api/logs/req-del-1", headers=auth_headers)
    assert res.status_code == 200
    assert db_session.query(PromptRecord).filter(PromptRecord.request_id == "req-del-1").count() == 0
    assert db_session.query(DetectionEvent).filter(DetectionEvent.request_id == "req-del-1").count() == 0
    assert db_session.query(PromptRecord).filter(PromptRecord.request_id == "req-keep-2").count() == 1
    assert db_session.query(DetectionEvent).filter(DetectionEvent.request_id == "req-keep-2").count() == 2


def test_check_constraint_rejects_invalid_decision(db_session):
    bad = PromptRecord(
        request_id="req-ck-bad",
        original_prompt_hash="hck",
        redacted_prompt="test",
        prompt_length=4,
        decision="MAYBE",
        attack_category="BENIGN",
        confidence=0.5,
        risk_score=0.5,
        detected_by="NONE",
        processing_time_ms=1.0,
        llm_called=False,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_downgrade_0001_then_upgrade_head_preserves_rule_id(tmp_path):
    db_path = tmp_path / "m0002_rt.db"
    eng = _make_engine(db_path)
    try:
        _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        with eng.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO prompt_records (
                        request_id, original_prompt_hash, redacted_prompt, prompt_length,
                        decision, attack_category, confidence, risk_score, detected_by,
                        processing_time_ms, llm_called, created_at
                    ) VALUES (
                        'req-rt-1', 'hrt', 'test', 4,
                        'BLOCK', 'JAILBREAK', 0.9, 0.9, 'BOTH',
                        1.0, 0, '2026-12-01 00:00:00'
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO detection_events (
                        request_id, rule_id, rule_code, model_version, detection_layer,
                        category, severity, confidence, reason, created_at
                    ) VALUES
                        ('req-rt-1', 'RULE-JB-002', 'RULE-JB-002', NULL, 'RULE_ENGINE', 'JAILBREAK', 'HIGH', 0.9, 'r', '2026-12-01 00:00:00'),
                        ('req-rt-1', 'v2-model', NULL, 'v2-model', 'ML_CLASSIFIER', 'JAILBREAK', 'HIGH', 0.9, 'm', '2026-12-01 00:00:00')
                    """
                )
            )

        _run_sqlite_safe_alembic(eng, command.downgrade, "0001_baseline")
        insp = inspect(eng)
        cols_after_down = {c["name"] for c in insp.get_columns("detection_events")}
        assert "rule_code" not in cols_after_down
        assert "model_version" not in cols_after_down
        assert insp.get_foreign_keys("detection_events") == []

        with eng.connect() as conn:
            rule_ids = [r[0] for r in conn.execute(text("SELECT rule_id FROM detection_events ORDER BY id")).fetchall()]
            assert rule_ids == ["RULE-JB-002", "v2-model"]

        _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        insp2 = inspect(eng)
        assert any(fk.get("name") == "fk_detection_events_request_id" for fk in insp2.get_foreign_keys("detection_events"))
        with eng.connect() as conn:
            rows = conn.execute(text("SELECT rule_code, model_version FROM detection_events ORDER BY id")).fetchall()
            assert rows == [("RULE-JB-002", None), (None, "v2-model")]
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
    finally:
        eng.dispose()
