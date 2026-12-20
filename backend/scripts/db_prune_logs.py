"""Opt-in audit log pruning script (defaults to dry-run; backs up before deleting)."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models.detection_event import DetectionEvent
from app.models.prompt_record import PromptRecord
from app.services.db_backup import create_backup

BATCH_SIZE = 500


def prune_logs(
    db: Session,
    older_than_days: int,
    apply: bool = False,
    backup_url: Optional[str] = None,
    backup_dest: Optional[Path] = None,
) -> Dict[str, Any]:
    """Identify (and optionally delete) prompt_records older than N days with FK cascade."""
    if older_than_days is None or older_than_days <= 0:
        raise ValueError(
            "Log pruning disabled: older_than_days must be greater than 0 "
            "(set --days or LOG_RETENTION_DAYS > 0)."
        )

    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    old_filter = PromptRecord.created_at < cutoff

    prompt_count = db.query(func.count(PromptRecord.id)).filter(old_filter).scalar() or 0
    oldest_ts, newest_ts = db.query(
        func.min(PromptRecord.created_at),
        func.max(PromptRecord.created_at),
    ).filter(old_filter).one()

    old_req_ids = db.query(PromptRecord.request_id).filter(old_filter).subquery()
    event_count = (
        db.query(func.count(DetectionEvent.id))
        .filter(DetectionEvent.request_id.in_(old_req_ids.select()))
        .scalar()
        or 0
    )

    summary: Dict[str, Any] = {
        "mode": "apply" if apply else "dry-run",
        "older_than_days": older_than_days,
        "cutoff_utc": cutoff.isoformat(),
        "prompt_records_matched": int(prompt_count),
        "detection_events_matched": int(event_count),
        "oldest_timestamp": oldest_ts.isoformat() if oldest_ts else None,
        "newest_timestamp": newest_ts.isoformat() if newest_ts else None,
        "prompt_records_deleted": 0,
        "backup_path": None,
    }

    if not apply:
        return summary

    # Ensure SQLite foreign key enforcement is active before deleting.
    bind = db.get_bind()
    if bind.dialect.name == "sqlite":
        fk_on = db.execute(text("PRAGMA foreign_keys")).scalar()
        if fk_on != 1:
            raise RuntimeError("Refusing to prune: SQLite PRAGMA foreign_keys is not ON.")

    # Always create a pre_prune safety backup before deleting any rows.
    if backup_url is None and bind.dialect.name == "sqlite" and bind.url.database:
        backup_url = str(bind.url)
    backup_res = create_backup(url=backup_url, dest_dir=backup_dest, label="pre_prune")
    summary["backup_path"] = str(backup_res.path)

    deleted_total = 0
    while True:
        batch = (
            db.query(PromptRecord)
            .filter(old_filter)
            .order_by(PromptRecord.id.asc())
            .limit(BATCH_SIZE)
            .all()
        )
        if not batch:
            break
        for record in batch:
            db.delete(record)
            deleted_total += 1
        db.commit()

    orphans = (
        db.execute(
            text(
                "SELECT COUNT(*) FROM detection_events "
                "WHERE request_id NOT IN (SELECT request_id FROM prompt_records)"
            )
        ).scalar()
        or 0
    )
    if orphans != 0:
        raise RuntimeError(f"Post-prune check failed: {orphans} orphan detection_events remain.")

    summary["prompt_records_deleted"] = deleted_total
    summary["orphan_detection_events"] = int(orphans)
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Opt-in pruning for old prompt_records audit logs.")
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Delete logs older than this many days (defaults to LOG_RETENTION_DAYS).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually back up and delete matching rows (default is dry-run).",
    )
    args = parser.parse_args(argv)

    days = settings.LOG_RETENTION_DAYS if args.days is None else args.days
    db = SessionLocal()
    try:
        summary = prune_logs(db, older_than_days=days, apply=args.apply)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(f"Mode: {summary['mode']} (older_than_days={summary['older_than_days']}, cutoff={summary['cutoff_utc']})")
    print(f"Matched prompt_records={summary['prompt_records_matched']}, cascaded detection_events={summary['detection_events_matched']}")
    print(f"Affected range: oldest={summary['oldest_timestamp']}, newest={summary['newest_timestamp']}")
    if summary["mode"] == "apply":
        print(f"Pre-prune backup: {summary['backup_path']}")
        print(f"Deleted prompt_records={summary['prompt_records_deleted']}, orphans={summary['orphan_detection_events']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
