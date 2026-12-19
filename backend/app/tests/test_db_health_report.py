"""Tests for read-only backend/scripts/db_health_report.py."""

import sys
from pathlib import Path

from alembic import command
from sqlalchemy import create_engine, text

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import _run_sqlite_safe_alembic
from scripts.db_health_report import run_report


def test_health_report_clean_db_has_no_fail(tmp_path):
    db_path = tmp_path / "healthy.db"
    url = f"sqlite:///{db_path.resolve().as_posix()}"
    eng = create_engine(url, connect_args={"check_same_thread": False})
    try:
        _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        with eng.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO prompt_records (
                        request_id, original_prompt_hash, redacted_prompt, prompt_length,
                        decision, attack_category, confidence, risk_score, detected_by,
                        processing_time_ms, llm_provider, llm_model, llm_called, created_at
                    ) VALUES (
                        'req-h-1', 'hash-h-1', 'hello', 5,
                        'ALLOW', 'BENIGN', 0.9, 0.1, 'NONE',
                        1.0, 'mock', 'demo-firewall-llm', 1, '2026-12-19 10:00:00.000000'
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
                    ) VALUES (
                        'req-h-1', 'RULE-DIR-001', 'RULE-DIR-001', NULL, 'RULE_ENGINE',
                        'DIRECT_PROMPT_INJECTION', 'HIGH', 0.9, 'test', '2026-12-19 10:00:00.000000'
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO model_metadata (
                        model_name, model_type, version, trained_at, artifact_path, active
                    ) VALUES (
                        'm1', 'tfidf-logreg', 'v1', '2026-12-19 10:00:00.000000', 'app/ml/artifacts', 1
                    )
                    """
                )
            )
    finally:
        eng.dispose()

    checks = run_report(url)
    by_name = {c.name: c for c in checks}
    assert not any(c.status == "FAIL" for c in checks), checks
    assert by_name["alembic_version"].status == "PASS"
    assert by_name["integrity_check"].status == "PASS"
    assert by_name["foreign_key_check"].status == "PASS"
    assert by_name["orphan_detection_events"].status == "PASS"
    assert by_name["active_model_metadata"].status == "PASS"
    assert by_name["legacy_rule_id_sentinel"].status == "PASS"


def test_health_report_flags_multiple_active_and_orphan_event(tmp_path):
    db_path = tmp_path / "broken.db"
    url = f"sqlite:///{db_path.resolve().as_posix()}"
    eng = create_engine(url, connect_args={"check_same_thread": False})
    try:
        _run_sqlite_safe_alembic(eng, command.upgrade, "head")
        with eng.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            conn.commit()
            conn.execute(text("DROP INDEX uq_model_metadata_single_active"))
            conn.execute(
                text(
                    """
                    INSERT INTO model_metadata (
                        model_name, model_type, version, trained_at, artifact_path, active
                    ) VALUES
                        ('m1', 'tfidf-logreg', 'v1', '2026-12-19 10:00:00.000000', 'app/ml/artifacts', 1),
                        ('m2', 'tfidf-logreg', 'v2', '2026-12-19 11:00:00.000000', 'app/ml/artifacts', 1)
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO detection_events (
                        request_id, rule_id, rule_code, model_version, detection_layer,
                        category, severity, confidence, reason, created_at
                    ) VALUES (
                        'req-missing', 'RULE-DIR-001', 'RULE-DIR-001', NULL, 'RULE_ENGINE',
                        'DIRECT_PROMPT_INJECTION', 'HIGH', 0.9, 'orphan', '2026-12-19 10:00:00.000000'
                    )
                    """
                )
            )
            conn.commit()
    finally:
        eng.dispose()

    checks = run_report(url)
    by_name = {c.name: c for c in checks}
    assert by_name["active_model_metadata"].status == "FAIL"
    assert by_name["orphan_detection_events"].status == "FAIL"
    assert by_name["foreign_key_check"].status == "FAIL"
