"""Read-only database health and data-quality report for PI_fireWall.

Usage:
    python scripts/db_health_report.py [--db <path or sqlalchemy url>]
"""

import argparse
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import sys
from typing import List, Optional
from urllib.parse import quote

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import RESOLVED_DATABASE_URL, build_alembic_config, format_database_target

LEGACY_ML_SENTINEL = "bypassed_by_rule_layer"

CHECK_SPECS = [
    ("prompt_records", "decision", ("ALLOW", "BLOCK", "REVIEW")),
    ("prompt_records", "detected_by", ("RULE_ENGINE", "ML_CLASSIFIER", "BOTH", "SESSION", "NONE")),
    ("detection_events", "detection_layer", ("RULE_ENGINE", "ML_CLASSIFIER", "SESSION")),
    ("users", "role", ("admin", "analyst", "viewer")),
    ("detection_rules", "severity", ("LOW", "MEDIUM", "HIGH", "CRITICAL")),
]


@dataclass
class Check:
    name: str
    status: str  # PASS | WARN | FAIL | INFO
    detail: str


def _normalize_target_url(target: Optional[str]) -> str:
    if not target:
        return RESOLVED_DATABASE_URL
    raw = str(target).strip()
    if "://" in raw:
        return raw
    abs_path = Path(raw).expanduser().resolve()
    return f"sqlite:///{abs_path.as_posix()}"


def _make_readonly_engine(url_str: str):
    parsed = make_url(url_str)
    if parsed.get_backend_name() == "sqlite" and parsed.database not in (None, "", ":memory:"):
        db_path = Path(parsed.database)
        if not db_path.is_absolute():
            db_path = (settings.BASE_DIR / db_path).resolve()
        else:
            db_path = db_path.resolve()
        if not db_path.exists():
            raise FileNotFoundError(f"SQLite database file not found: {db_path}")
        uri = f"file:{quote(db_path.as_posix(), safe='/:')}?mode=ro"
        wal_path = Path(f"{db_path}-wal")

        def _connect_ro():
            try:
                return sqlite3.connect(uri, uri=True, check_same_thread=False)
            except sqlite3.OperationalError:
                # Fall back to immutable=1 only when no -wal sidecar exists.
                if wal_path.exists():
                    raise
                imm_uri = f"file:{quote(db_path.as_posix(), safe='/:')}?immutable=1"
                return sqlite3.connect(imm_uri, uri=True, check_same_thread=False)

        return create_engine("sqlite://", creator=_connect_ro, poolclass=NullPool), True, str(db_path)

    is_sqlite = parsed.get_backend_name() == "sqlite"
    return create_engine(url_str, poolclass=NullPool), is_sqlite, format_database_target(url_str)


def _expected_migration_head() -> Optional[str]:
    script_dir = ScriptDirectory.from_config(build_alembic_config())
    return script_dir.get_current_head()


def run_report(url: Optional[str] = None) -> List[Check]:
    """Run read-only health and data-quality checks and return a list of Check results."""
    resolved_url = _normalize_target_url(url)
    engine, is_sqlite, display_target = _make_readonly_engine(resolved_url)
    checks: List[Check] = [Check("target", "INFO", display_target)]

    try:
        expected_head = _expected_migration_head()
        insp = inspect(engine)
        tables = sorted(set(insp.get_table_names()))
        table_set = set(tables)

        with engine.connect() as conn:
            # 1. Alembic revision vs migration head
            if "alembic_version" not in table_set:
                checks.append(
                    Check(
                        "alembic_version",
                        "FAIL",
                        f"missing alembic_version table (expected head={expected_head})",
                    )
                )
            else:
                revs = [
                    r[0]
                    for r in conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
                ]
                if revs == [expected_head]:
                    checks.append(Check("alembic_version", "PASS", f"at head {expected_head}"))
                else:
                    checks.append(
                        Check(
                            "alembic_version",
                            "FAIL",
                            f"current={revs}, expected=[{expected_head}]",
                        )
                    )

            # 2. SQLite integrity_check and foreign_key_check
            if is_sqlite:
                ic_rows = conn.execute(text("PRAGMA integrity_check")).fetchall()
                if ic_rows == [("ok",)]:
                    checks.append(Check("integrity_check", "PASS", "ok"))
                else:
                    checks.append(Check("integrity_check", "FAIL", f"{ic_rows[:5]}"))

                fk_rows = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
                if not fk_rows:
                    checks.append(Check("foreign_key_check", "PASS", "0 issues"))
                else:
                    checks.append(
                        Check(
                            "foreign_key_check",
                            "FAIL",
                            f"{len(fk_rows)} violation(s), sample={fk_rows[:5]}",
                        )
                    )
            else:
                checks.append(Check("integrity_check", "INFO", "skipped (non-SQLite dialect)"))
                checks.append(Check("foreign_key_check", "INFO", "skipped (non-SQLite dialect)"))

            # 3. Row counts per table
            counts = {}
            for tbl in tables:
                counts[tbl] = conn.execute(text(f'SELECT COUNT(*) FROM "{tbl}"')).scalar() or 0
            counts_text = ", ".join(f"{k}={v}" for k, v in counts.items())
            checks.append(Check("row_counts", "INFO", counts_text or "no tables"))

            # 4. Orphan detection_events
            if {"detection_events", "prompt_records"}.issubset(table_set):
                orphans = (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM detection_events "
                            "WHERE request_id NOT IN (SELECT request_id FROM prompt_records)"
                        )
                    ).scalar()
                    or 0
                )
                checks.append(
                    Check(
                        "orphan_detection_events",
                        "PASS" if orphans == 0 else "FAIL",
                        f"count={orphans}",
                    )
                )

            # 5. Active model_metadata rows (1=PASS, 0=WARN, >1=FAIL)
            if "model_metadata" in table_set:
                active_expr = "active = 1" if is_sqlite else "active = TRUE"
                active_count = (
                    conn.execute(
                        text(f"SELECT COUNT(*) FROM model_metadata WHERE {active_expr}")
                    ).scalar()
                    or 0
                )
                if active_count == 1:
                    mm_status = "PASS"
                elif active_count == 0:
                    mm_status = "WARN"
                else:
                    mm_status = "FAIL"
                checks.append(
                    Check("active_model_metadata", mm_status, f"active_count={active_count}")
                )

            # 6. CHECK-value violations
            violations = []
            for table, col, allowed in CHECK_SPECS:
                if table not in table_set:
                    continue
                in_list = ", ".join(f"'{v}'" for v in allowed)
                bad = conn.execute(
                    text(
                        f"SELECT {col}, COUNT(*) FROM {table} "
                        f"WHERE {col} IS NULL OR {col} NOT IN ({in_list}) "
                        f"GROUP BY {col}"
                    )
                ).fetchall()
                if bad:
                    bad_fmt = ", ".join(f"{val!r}({cnt})" for val, cnt in bad)
                    violations.append(f"{table}.{col}: {bad_fmt}")
            if violations:
                checks.append(Check("check_values", "FAIL", "; ".join(violations)))
            else:
                checks.append(Check("check_values", "PASS", "all 5 CHECK columns valid"))

            # 7. Legacy rule_id sentinel
            if "detection_events" in table_set:
                sentinels = (
                    conn.execute(
                        text("SELECT COUNT(*) FROM detection_events WHERE rule_id = :sentinel"),
                        {"sentinel": LEGACY_ML_SENTINEL},
                    ).scalar()
                    or 0
                )
                checks.append(
                    Check(
                        "legacy_rule_id_sentinel",
                        "PASS" if sentinels == 0 else "FAIL",
                        f"count={sentinels}",
                    )
                )

            # 8. prompt_records data-quality checks
            if "prompt_records" in table_set:
                true_expr = "1" if is_sqlite else "TRUE"
                false_expr = "0" if is_sqlite else "FALSE"

                null_model = (
                    conn.execute(
                        text(
                            f"SELECT COUNT(*) FROM prompt_records "
                            f"WHERE llm_called = {true_expr} AND llm_model IS NULL"
                        )
                    ).scalar()
                    or 0
                )
                checks.append(
                    Check(
                        "llm_called_null_model",
                        "PASS" if null_model == 0 else "WARN",
                        f"count={null_model}",
                    )
                )

                provider_no_call = (
                    conn.execute(
                        text(
                            f"SELECT COUNT(*) FROM prompt_records "
                            f"WHERE llm_called = {false_expr} AND llm_provider IS NOT NULL"
                        )
                    ).scalar()
                    or 0
                )
                checks.append(
                    Check(
                        "llm_provider_set_when_not_called",
                        "INFO",
                        f"count={provider_no_call} (legacy rows from pre-Module 4 logging bug)",
                    )
                )

                dup_groups = (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM ("
                            "SELECT original_prompt_hash FROM prompt_records "
                            "GROUP BY original_prompt_hash HAVING COUNT(*) > 1"
                            ") d"
                        )
                    ).scalar()
                    or 0
                )
                dup_extra = (
                    conn.execute(
                        text(
                            "SELECT COALESCE(SUM(cnt - 1), 0) FROM ("
                            "SELECT COUNT(*) AS cnt FROM prompt_records "
                            "GROUP BY original_prompt_hash HAVING COUNT(*) > 1"
                            ") d"
                        )
                    ).scalar()
                    or 0
                )
                checks.append(
                    Check(
                        "duplicate_prompt_hashes",
                        "INFO",
                        f"duplicate_groups={dup_groups}, extra_rows={dup_extra}",
                    )
                )

                ts_min, ts_max = conn.execute(
                    text("SELECT MIN(created_at), MAX(created_at) FROM prompt_records")
                ).fetchone()
                checks.append(
                    Check("prompt_records_timestamps", "INFO", f"min={ts_min}, max={ts_max}")
                )

            # 9. detection_rules calibrated_precision NULL count
            if "detection_rules" in table_set:
                null_prec = (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM detection_rules "
                            "WHERE calibrated_precision IS NULL"
                        )
                    ).scalar()
                    or 0
                )
                checks.append(
                    Check(
                        "rules_null_calibrated_precision",
                        "INFO",
                        f"count={null_prec}",
                    )
                )
    finally:
        engine.dispose()

    return checks


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only PI_fireWall database health report.")
    parser.add_argument(
        "--db",
        default=None,
        help="Path to SQLite DB file or SQLAlchemy URL (defaults to app RESOLVED_DATABASE_URL).",
    )
    args = parser.parse_args(argv)

    checks = run_report(args.db)
    for chk in checks:
        print(f"[{chk.status:<4}] {chk.name}: {chk.detail}")

    fails = sum(1 for c in checks if c.status == "FAIL")
    warns = sum(1 for c in checks if c.status == "WARN")
    print(f"\nSummary: {len(checks)} checks, {fails} FAIL, {warns} WARN")
    return 1 if fails > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
