"""CLI wrapper for creating and verifying SQLite database backups."""

import argparse
from pathlib import Path
import sys
from typing import List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.db_backup import create_backup, restore_check


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Create or verify PI_fireWall SQLite backups.")
    parser.add_argument("--label", default="manual", help="Backup filename label (default: manual).")
    parser.add_argument("--keep", type=int, default=None, help="Number of rotatable backups to retain.")
    parser.add_argument("--dest", default=None, help="Destination backup directory.")
    parser.add_argument("--url", default=None, help="Optional database URL override.")
    parser.add_argument("--check", default=None, help="Verify an existing backup file instead of creating one.")
    args = parser.parse_args(argv)

    try:
        if args.check:
            info = restore_check(args.check)
            print(
                f"OK check path={info['path']} integrity={info['integrity']} "
                f"revision={info['revision']} tables={len(info['row_counts'])} "
                f"counts={info['row_counts']}"
            )
            return 0

        res = create_backup(url=args.url, dest_dir=args.dest, label=args.label, keep=args.keep)
        print(
            f"OK backup path={res.path} size={res.size} sha256={res.sha256} "
            f"integrity={res.integrity} counts={res.row_counts}"
        )
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
