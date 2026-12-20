"""SQLite backup and verification service using the sqlite3 backup API."""

from dataclasses import dataclass
from datetime import datetime
import hashlib
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, Optional
from urllib.parse import quote

from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url

from app.config import settings
from app.database import RESOLVED_DATABASE_URL, build_alembic_config

logger = logging.getLogger(__name__)

ROTATABLE_LABELS = {"manual", "scheduled"}


@dataclass
class BackupResult:
    path: Path
    sha256: str
    size: int
    integrity: str
    row_counts: Dict[str, int]


def _resolve_backup_dir(dest_dir: Optional[str | Path]) -> Path:
    raw = Path(dest_dir) if dest_dir is not None else Path(settings.BACKUP_DIR)
    if not raw.is_absolute():
        raw = settings.BASE_DIR.parent / raw
    raw.mkdir(parents=True, exist_ok=True)
    return raw.resolve()


def _resolve_sqlite_path(url: Optional[str]) -> Path:
    target_url = url if url is not None else RESOLVED_DATABASE_URL
    parsed = make_url(target_url)
    if parsed.get_backend_name() != "sqlite":
        raise NotImplementedError(
            "Automated backups are only implemented for SQLite. "
            "For PostgreSQL, use pg_dump."
        )
    db_path = parsed.database
    if not db_path or db_path == ":memory:":
        raise ValueError("Cannot back up an in-memory SQLite database.")
    path = Path(db_path)
    if not path.is_absolute():
        path = (settings.BASE_DIR / path).resolve()
    else:
        path = path.resolve()
    if not path.exists():
        raise FileNotFoundError(f"SQLite database file not found: {path}")
    return path


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _table_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    cur = conn.cursor()
    tables = [
        r[0]
        for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    return {t: int(cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in tables}


def _open_readonly(path: Path) -> sqlite3.Connection:
    uri = f"file:{quote(path.as_posix(), safe='/:')}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _rotate_backups(backup_dir: Path, label: str, keep: int) -> None:
    if label not in ROTATABLE_LABELS or label.startswith("pre_"):
        return
    if keep <= 0:
        return

    pattern = re.compile(rf"^firewall_\d{{8}}_\d{{6}}_{re.escape(label)}\.db$")
    candidates = sorted(
        (p for p in backup_dir.iterdir() if p.is_file() and pattern.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    for stale in candidates[keep:]:
        stale.unlink()
        logger.info("Rotated old backup: %s", stale)


def create_backup(
    url: Optional[str] = None,
    dest_dir: Optional[str | Path] = None,
    label: str = "manual",
    keep: Optional[int] = None,
) -> BackupResult:
    """Create and verify a consistent SQLite backup using sqlite3 source.backup(dest)."""
    safe_label = re.sub(r"[^A-Za-z0-9_-]", "_", label.strip() or "manual")
    src_path = _resolve_sqlite_path(url)
    target_dir = _resolve_backup_dir(dest_dir)
    keep_count = settings.BACKUP_KEEP if keep is None else int(keep)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    final_name = f"firewall_{ts}_{safe_label}.db"
    final_path = target_dir / final_name
    tmp_path = target_dir / f".{final_name}.tmp"

    last_mismatch = None
    src_counts: Dict[str, int] = {}
    dst_counts: Dict[str, int] = {}
    integrity = "unknown"

    for attempt in range(2):
        if tmp_path.exists():
            tmp_path.unlink()
        src = _open_readonly(src_path)
        dst = sqlite3.connect(str(tmp_path))
        try:
            src.execute("BEGIN")
            src_counts = _table_counts(src)
            src.backup(dst)
            src.rollback()
        except Exception:
            dst.close()
            src.close()
            if tmp_path.exists():
                tmp_path.unlink()
            raise
        else:
            dst.close()
            src.close()

        # Verify integrity and row counts on the temporary backup before renaming.
        check_conn = _open_readonly(tmp_path)
        try:
            ic_rows = check_conn.execute("PRAGMA integrity_check").fetchall()
            integrity = ic_rows[0][0] if ic_rows == [("ok",)] else str(ic_rows)
            dst_counts = _table_counts(check_conn)
        finally:
            check_conn.close()

        if integrity != "ok":
            tmp_path.unlink(missing_ok=True)
            raise RuntimeError(f"Backup integrity_check failed: {integrity}")

        if dst_counts == src_counts:
            last_mismatch = None
            break
        last_mismatch = f"attempt {attempt + 1}: src={src_counts} dst={dst_counts}"
        tmp_path.unlink(missing_ok=True)

    if last_mismatch is not None:
        raise RuntimeError(f"Backup row counts differed from source after retry ({last_mismatch})")

    tmp_path.replace(final_path)
    digest = _sha256_file(final_path)
    size = final_path.stat().st_size

    _rotate_backups(target_dir, safe_label, keep_count)
    logger.info("Created verified SQLite backup: %s (%d bytes)", final_path, size)
    return BackupResult(
        path=final_path,
        sha256=digest,
        size=size,
        integrity=integrity,
        row_counts=dst_counts,
    )


def restore_check(backup_path: str | Path) -> Dict[str, Any]:
    """Verify a backup file opens, passes integrity_check, and is at a known Alembic revision."""
    path = Path(backup_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Backup file not found: {path}")

    script_dir = ScriptDirectory.from_config(build_alembic_config())
    known_revs = {rev.revision for rev in script_dir.walk_revisions()}

    conn = _open_readonly(path)
    try:
        ic_rows = conn.execute("PRAGMA integrity_check").fetchall()
        if ic_rows != [("ok",)]:
            raise RuntimeError(f"Backup integrity_check failed: {ic_rows}")
        counts = _table_counts(conn)
        if "alembic_version" not in counts:
            raise RuntimeError("Backup is missing alembic_version table.")
        revs = [r[0] for r in conn.execute("SELECT version_num FROM alembic_version").fetchall()]
    finally:
        conn.close()

    if len(revs) != 1 or revs[0] not in known_revs:
        raise RuntimeError(f"Backup has unknown alembic revision(s): {revs}")

    return {
        "path": str(path),
        "integrity": "ok",
        "revision": revs[0],
        "known_revision": True,
        "row_counts": counts,
    }
