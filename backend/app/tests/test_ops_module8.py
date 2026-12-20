"""Tests for Module 8: backups/rotation, log pruning, timeline buckets, WAL shutdown, delete audit log."""

from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import sqlite3
import sys

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import _run_sqlite_safe_alembic, create_app_engine, shutdown_database
from app.models.dataset_record import DatasetRecord
from app.models.detection_event import DetectionEvent
from app.models.model_metadata import ModelMetadata
from app.models.prompt_record import PromptRecord
from app.models.rule import DetectionRule
from app.models.user import User
from app.services.db_backup import create_backup, restore_check
from app.services.metrics_service import metrics_service
from scripts.db_prune_logs import prune_logs


def _make_migrated_temp_db(tmp_path: Path, name: str = "ops.db"):
    db_path = tmp_path / name
    url = f"sqlite:///{db_path.resolve().as_posix()}"
    eng = create_app_engine(url)
    _run_sqlite_safe_alembic(eng, command.upgrade, "head")
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    return db_path, url, eng, LocalSession


def test_backup_create_restore_check_rotation_and_postgres_guard(tmp_path):
    db_path, url, eng, LocalSession = _make_migrated_temp_db(tmp_path)
    backup_dir = tmp_path / "baks"
    backup_dir.mkdir()
    try:
        with LocalSession() as db:
            db.add(
                PromptRecord(
                    request_id="req-bak-1",
                    original_prompt_hash="hbak1",
                    redacted_prompt="hello",
                    prompt_length=5,
                    decision="ALLOW",
                    attack_category="BENIGN",
                    confidence=0.9,
                    risk_score=0.1,
                    detected_by="NONE",
                    processing_time_ms=1.0,
                    llm_called=False,
                    created_at=datetime.now(timezone.utc),
                )
            )
            db.commit()

        # Pre-existing safety backup and older manual backups.
        pre_safety = backup_dir / "firewall_20261201_000000_pre_module0.db"
        pre_safety.write_bytes(b"keep-me")
        old_m1 = backup_dir / "firewall_20261201_000001_manual.db"
        old_m2 = backup_dir / "firewall_20261201_000002_manual.db"
        old_m1.write_bytes(b"old1")
        old_m2.write_bytes(b"old2")

        res = create_backup(url=url, dest_dir=backup_dir, label="manual", keep=2)
        assert res.path.exists()
        assert res.integrity == "ok"
        assert res.row_counts["prompt_records"] == 1
        assert len(res.sha256) == 64

        # pre_* safety backup untouched; oldest manual rotated out; 2 manual backups remain.
        assert pre_safety.exists()
        assert not old_m1.exists()
        assert old_m2.exists()
        assert res.path.exists()

        chk = restore_check(res.path)
        assert chk["integrity"] == "ok"
        assert chk["known_revision"] is True
        assert chk["revision"] == "0003_model_registry"

        # Unknown alembic revision must fail restore_check.
        bad_bak = backup_dir / "bad_rev.db"
        bad_bak.write_bytes(res.path.read_bytes())
        con = sqlite3.connect(str(bad_bak))
        try:
            con.execute("UPDATE alembic_version SET version_num = '9999_unknown'")
            con.commit()
        finally:
            con.close()
        with pytest.raises(RuntimeError, match="unknown alembic revision"):
            restore_check(bad_bak)

        with pytest.raises(NotImplementedError, match="pg_dump"):
            create_backup(url="postgresql://user:pass@localhost:5432/db", dest_dir=backup_dir)
    finally:
        eng.dispose()


def test_prune_logs_dry_run_apply_backup_and_guards(tmp_path):
    _, url, eng, LocalSession = _make_migrated_temp_db(tmp_path, "prune.db")
    backup_dir = tmp_path / "prune_baks"
    try:
        now = datetime.now(timezone.utc)
        old_dt = now - timedelta(days=45)
        new_dt = now - timedelta(days=2)

        with LocalSession() as db:
            db.add(User(username="u1", password_hash="x", role="admin", is_active=True))
            db.add(
                DetectionRule(
                    rule_code="RULE-T-1", name="r", description="d", category="JAILBREAK",
                    pattern_type="keyword", pattern="dan", severity="HIGH",
                )
            )
            db.add(
                ModelMetadata(
                    model_name="m", model_type="tfidf-logreg", version="v-prune",
                    artifact_path="app/ml/artifacts", active=True,
                )
            )
            db.add(
                DatasetRecord(name="ds1", filename="f.csv", row_count=1, class_distribution="{}")
            )
            db.add(
                PromptRecord(
                    request_id="req-old", original_prompt_hash="h-old", redacted_prompt="old",
                    prompt_length=3, decision="BLOCK", attack_category="JAILBREAK",
                    confidence=0.9, risk_score=0.9, detected_by="RULE_ENGINE",
                    processing_time_ms=1.0, llm_called=False, created_at=old_dt,
                )
            )
            db.add(
                DetectionEvent(
                    request_id="req-old", rule_id="RULE-T-1", rule_code="RULE-T-1",
                    detection_layer="RULE_ENGINE", category="JAILBREAK", severity="HIGH",
                    confidence=0.9, reason="old hit", created_at=old_dt,
                )
            )
            db.add(
                PromptRecord(
                    request_id="req-new", original_prompt_hash="h-new", redacted_prompt="new",
                    prompt_length=3, decision="ALLOW", attack_category="BENIGN",
                    confidence=0.9, risk_score=0.1, detected_by="NONE",
                    processing_time_ms=1.0, llm_called=False, created_at=new_dt,
                )
            )
            db.commit()

            with pytest.raises(ValueError, match="greater than 0"):
                prune_logs(db, older_than_days=0, apply=False)

            dry = prune_logs(db, older_than_days=30, apply=False, backup_url=url, backup_dest=backup_dir)
            assert dry["prompt_records_matched"] == 1
            assert dry["detection_events_matched"] == 1
            assert dry["backup_path"] is None
            assert db.query(PromptRecord).count() == 2
            assert db.query(DetectionEvent).count() == 1

            applied = prune_logs(db, older_than_days=30, apply=True, backup_url=url, backup_dest=backup_dir)
            assert applied["prompt_records_deleted"] == 1
            assert applied["orphan_detection_events"] == 0
            assert applied["backup_path"] is not None
            bak_path = Path(applied["backup_path"])
            assert bak_path.exists()
            assert "pre_prune" in bak_path.name

            # Backup captured pre-delete state (2 prompts, 1 event).
            bak_info = restore_check(bak_path)
            assert bak_info["row_counts"]["prompt_records"] == 2
            assert bak_info["row_counts"]["detection_events"] == 1

            # Only old prompt and its event deleted; newer prompt and all non-log tables untouched.
            assert [r.request_id for r in db.query(PromptRecord).all()] == ["req-new"]
            assert db.query(DetectionEvent).count() == 0
            assert db.query(User).count() == 1
            assert db.query(DetectionRule).count() == 1
            assert db.query(ModelMetadata).count() == 1
            assert db.query(DatasetRecord).count() == 1
    finally:
        eng.dispose()


def test_metrics_timeline_bucket_placement_and_empty_db(tmp_path):
    _, _, eng, LocalSession = _make_migrated_temp_db(tmp_path, "timeline.db")
    try:
        with LocalSession() as db:
            empty_tl = metrics_service.get_timeline(db, hours=24)
            assert len(empty_tl) == 24
            assert all(b["total"] == 0 for b in empty_tl)
            assert len({b["timestamp"] for b in empty_tl}) == 24

            now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
            db.add_all([
                PromptRecord(
                    request_id="req-tl-now", original_prompt_hash="h1", redacted_prompt="now",
                    prompt_length=3, decision="ALLOW", attack_category="BENIGN",
                    confidence=0.9, risk_score=0.1, detected_by="NONE",
                    processing_time_ms=10.0, llm_called=False, created_at=now_hour + timedelta(minutes=5),
                ),
                PromptRecord(
                    request_id="req-tl-23h", original_prompt_hash="h2", redacted_prompt="23h",
                    prompt_length=3, decision="BLOCK", attack_category="JAILBREAK",
                    confidence=0.9, risk_score=0.9, detected_by="RULE_ENGINE",
                    processing_time_ms=20.0, llm_called=False, created_at=now_hour - timedelta(hours=23),
                ),
                PromptRecord(
                    request_id="req-tl-25h", original_prompt_hash="h3", redacted_prompt="25h",
                    prompt_length=3, decision="BLOCK", attack_category="JAILBREAK",
                    confidence=0.9, risk_score=0.9, detected_by="RULE_ENGINE",
                    processing_time_ms=30.0, llm_called=False, created_at=now_hour - timedelta(hours=25),
                ),
            ])
            db.commit()

            tl = metrics_service.get_timeline(db, hours=24)
            assert len(tl) == 24
            assert len({b["timestamp"] for b in tl}) == 24
            assert tl[-1]["total"] == 1 and tl[-1]["allowed"] == 1
            assert tl[0]["total"] == 1 and tl[0]["blocked"] == 1
            assert sum(b["total"] for b in tl) == 2  # 25h-old record excluded
    finally:
        eng.dispose()


def test_shutdown_database_checkpoints_and_removes_wal(tmp_path):
    db_path, _, eng, _ = _make_migrated_temp_db(tmp_path, "shutdown.db")
    with eng.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO prompt_records (
                    request_id, original_prompt_hash, redacted_prompt, prompt_length,
                    decision, attack_category, confidence, risk_score, detected_by,
                    processing_time_ms, llm_called, created_at
                ) VALUES (
                    'req-wal-1', 'hwal', 'wal write', 9,
                    'ALLOW', 'BENIGN', 0.9, 0.1, 'NONE',
                    1.0, 0, '2026-12-20 10:00:00.000000'
                )
                """
            )
        )
    shutdown_database(eng)
    wal_path = Path(f"{db_path}-wal")
    assert not wal_path.exists()
    assert db_path.exists()


def test_delete_log_emits_audit_log_line(client, db_session, auth_headers, caplog):
    now = datetime.now(timezone.utc)
    db_session.add(
        PromptRecord(
            request_id="req-audit-del", original_prompt_hash="haudit", redacted_prompt="delete me",
            prompt_length=9, decision="BLOCK", attack_category="JAILBREAK",
            confidence=0.9, risk_score=0.9, detected_by="RULE_ENGINE",
            processing_time_ms=1.0, llm_called=False, created_at=now,
        )
    )
    db_session.add(
        DetectionEvent(
            request_id="req-audit-del", rule_id="RULE-JB-001", rule_code="RULE-JB-001",
            detection_layer="RULE_ENGINE", category="JAILBREAK", severity="HIGH",
            confidence=0.9, reason="hit", created_at=now,
        )
    )
    db_session.commit()

    with caplog.at_level(logging.INFO, logger="app.api.logs"):
        res = client.delete("/api/logs/req-audit-del", headers=auth_headers)
    assert res.status_code == 200
    assert any(
        "admin_tester" in r.message
        and "req-audit-del" in r.message
        and "events_removed=1" in r.message
        for r in caplog.records
    ), [r.message for r in caplog.records]
