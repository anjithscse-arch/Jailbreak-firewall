"""Tests for Alembic baseline migration, drift checks, legacy adoption, and round-trip safety."""

import sqlite3
from pathlib import Path

from alembic import command
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401
from app.database import Base, build_alembic_config, init_db


def _make_sqlite_engine(db_path: Path):
    return create_engine(
        f"sqlite:///{db_path.resolve().as_posix()}",
        connect_args={"check_same_thread": False},
    )


def _run_cmd(engine, fn, *args):
    cfg = build_alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        fn(cfg, *args)


def _alembic_revision(db_path: Path):
    con = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT version_num FROM alembic_version").fetchall()
        return [r[0] for r in rows]
    finally:
        con.close()


def test_upgrade_head_creates_all_tables_and_alembic_version(tmp_path):
    db_path = tmp_path / "fresh.db"
    eng = _make_sqlite_engine(db_path)
    try:
        _run_cmd(eng, command.upgrade, "head")
        tables = set(inspect(eng).get_table_names())
    finally:
        eng.dispose()

    expected_app_tables = {
        "dataset_records",
        "detection_events",
        "detection_rules",
        "model_metadata",
        "prompt_records",
        "users",
    }
    assert expected_app_tables.issubset(tables)
    assert "alembic_version" in tables
    assert _alembic_revision(db_path) == ["0001_baseline"]


def test_schema_matches_metadata_no_drift(tmp_path):
    db_path = tmp_path / "drift.db"
    eng = _make_sqlite_engine(db_path)
    try:
        _run_cmd(eng, command.upgrade, "head")
        insp = inspect(eng)
        db_tables = set(insp.get_table_names()) - {"alembic_version"}
        meta_tables = set(Base.metadata.tables.keys())
        assert db_tables == meta_tables

        for table_name, table in Base.metadata.tables.items():
            db_cols = {c["name"]: bool(c["nullable"]) for c in insp.get_columns(table_name)}
            meta_cols = {c.name: bool(c.nullable) for c in table.columns}
            assert db_cols == meta_cols, f"Column/nullability mismatch in {table_name}"

            db_uniques = {tuple(u["column_names"]) for u in insp.get_unique_constraints(table_name)}
            meta_uniques = {
                tuple(col.name for col in cons.columns)
                for cons in table.constraints
                if isinstance(cons, sa.UniqueConstraint)
            }
            assert db_uniques == meta_uniques, f"Unique constraint mismatch in {table_name}"

            db_indexes = {
                (idx["name"], tuple(idx["column_names"]), bool(idx["unique"]))
                for idx in insp.get_indexes(table_name)
            }
            meta_indexes = {
                (idx.name, tuple(col.name for col in idx.columns), bool(idx.unique))
                for idx in table.indexes
            }
            assert db_indexes == meta_indexes, f"Index mismatch in {table_name}"
    finally:
        eng.dispose()


def test_legacy_db_adoption_adds_columns_stamps_and_preserves_rows(tmp_path):
    db_path = tmp_path / "legacy.db"
    con = sqlite3.connect(str(db_path))
    try:
        con.executescript(
            """
            CREATE TABLE users (
                id INTEGER NOT NULL PRIMARY KEY,
                username VARCHAR(64) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(32) NOT NULL,
                is_active BOOLEAN NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE detection_rules (
                id INTEGER NOT NULL PRIMARY KEY,
                rule_code VARCHAR(64) NOT NULL UNIQUE,
                name VARCHAR(128) NOT NULL,
                description TEXT NOT NULL,
                category VARCHAR(64) NOT NULL,
                pattern_type VARCHAR(32) NOT NULL,
                pattern TEXT NOT NULL,
                severity VARCHAR(32) NOT NULL,
                weight FLOAT NOT NULL,
                enabled BOOLEAN NOT NULL,
                case_sensitive BOOLEAN NOT NULL,
                created_by VARCHAR(64) NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE prompt_records (
                id INTEGER NOT NULL PRIMARY KEY,
                request_id VARCHAR(64) NOT NULL UNIQUE,
                conversation_id VARCHAR(64),
                user_id VARCHAR(64),
                original_prompt_hash VARCHAR(64) NOT NULL,
                redacted_prompt TEXT NOT NULL,
                prompt_length INTEGER NOT NULL,
                decision VARCHAR(16) NOT NULL,
                attack_category VARCHAR(64) NOT NULL,
                confidence FLOAT NOT NULL,
                risk_score FLOAT NOT NULL,
                detected_by VARCHAR(32) NOT NULL,
                processing_time_ms FLOAT NOT NULL,
                llm_provider VARCHAR(32),
                llm_model VARCHAR(64),
                llm_called BOOLEAN NOT NULL,
                llm_response TEXT,
                created_at DATETIME NOT NULL
            );
            INSERT INTO detection_rules VALUES (
                1, 'RULE-OLD-1', 'Old Rule', 'Legacy row', 'JAILBREAK', 'keyword',
                'dan', 'HIGH', 1.0, 1, 0, 'seed', '2026-09-09 00:00:00', '2026-09-09 00:00:00'
            );
            INSERT INTO prompt_records VALUES (
                1, 'req-legacy-1', 'conv-1', NULL, 'hash1', 'hello world', 11,
                'ALLOW', 'BENIGN', 0.9, 0.1, 'NONE', 1.5, 'mock', NULL, 0, NULL,
                '2026-09-09 00:00:00'
            );
            """
        )
        con.commit()
    finally:
        con.close()

    eng = _make_sqlite_engine(db_path)
    try:
        init_db(target_engine=eng)
        # Calling init_db a second time (as seed_all does) must be a harmless no-op.
        init_db(target_engine=eng)

        insp = inspect(eng)
        rule_cols = {c["name"] for c in insp.get_columns("detection_rules")}
        prompt_cols = {c["name"] for c in insp.get_columns("prompt_records")}
        assert {"calibrated_precision", "train_attack_hits", "train_benign_hits"}.issubset(rule_cols)
        assert {"turn_suspicion", "session_risk"}.issubset(prompt_cols)

        with eng.connect() as conn:
            rule_row = conn.execute(
                text("SELECT rule_code, train_attack_hits, train_benign_hits FROM detection_rules WHERE id = 1")
            ).fetchone()
            prompt_row = conn.execute(
                text("SELECT request_id, redacted_prompt, turn_suspicion, session_risk FROM prompt_records WHERE id = 1")
            ).fetchone()
            assert rule_row == ("RULE-OLD-1", 0, 0)
            assert prompt_row == ("req-legacy-1", "hello world", None, None)
    finally:
        eng.dispose()

    assert _alembic_revision(db_path) == ["0001_baseline"]


def test_upgrade_head_twice_is_noop(tmp_path):
    db_path = tmp_path / "idempotent.db"
    eng = _make_sqlite_engine(db_path)
    try:
        _run_cmd(eng, command.upgrade, "head")
        first_tables = sorted(inspect(eng).get_table_names())
        _run_cmd(eng, command.upgrade, "head")
        second_tables = sorted(inspect(eng).get_table_names())
        assert first_tables == second_tables
    finally:
        eng.dispose()

    assert _alembic_revision(db_path) == ["0001_baseline"]


def test_downgrade_base_then_upgrade_head(tmp_path):
    db_path = tmp_path / "roundtrip.db"
    eng = _make_sqlite_engine(db_path)
    try:
        _run_cmd(eng, command.upgrade, "head")
        assert len(set(inspect(eng).get_table_names()) - {"alembic_version"}) == 6

        _run_cmd(eng, command.downgrade, "base")
        assert set(inspect(eng).get_table_names()) - {"alembic_version"} == set()

        _run_cmd(eng, command.upgrade, "head")
        assert len(set(inspect(eng).get_table_names()) - {"alembic_version"}) == 6
    finally:
        eng.dispose()

    assert _alembic_revision(db_path) == ["0001_baseline"]
