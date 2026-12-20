"""CLI runner for gated continuous learning (defaults to --dry-run)."""

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import sessionmaker

from app.database import SessionLocal, create_app_engine
from app.services.continuous_learning_service import ContinuousLearningService


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run gated continuous learning pipeline.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Inspect datasets and eligible logs without training.")
    mode.add_argument("--promote", action="store_true", help="Train candidate, evaluate gate, and promote if passing.")
    parser.add_argument("--db", default=None, help="Optional SQLite path or SQLAlchemy URL.")
    parser.add_argument("--data-dir", default=None, help="Optional data directory override.")
    parser.add_argument("--artifacts-dir", default=None, help="Optional serving artifacts directory override.")
    parser.add_argument("--versions-dir", default=None, help="Optional versioned artifacts directory override.")
    parser.add_argument("--tolerance", type=float, default=0.01, help="Quality gate regression tolerance.")
    args = parser.parse_args(argv)

    dry_run = not args.promote

    svc = ContinuousLearningService(
        data_dir=Path(args.data_dir) if args.data_dir else None,
        artifacts_dir=Path(args.artifacts_dir) if args.artifacts_dir else None,
        versions_dir=Path(args.versions_dir) if args.versions_dir else None,
        tolerance=args.tolerance,
    )

    eng = None
    if args.db:
        url = args.db if "://" in args.db else f"sqlite:///{Path(args.db).resolve().as_posix()}"
        eng = create_app_engine(url)
        db = sessionmaker(autocommit=False, autoflush=False, bind=eng)()
    else:
        db = SessionLocal()

    try:
        result = svc.retrain_from_security_database(db, dry_run=dry_run)
        print(json.dumps(result, indent=2, default=str))
        return 0
    finally:
        db.close()
        if eng is not None:
            eng.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
