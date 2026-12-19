"""Enforce single active model row via partial unique index and normalize artifact paths.

Revision ID: 0003_model_registry
Revises: 0002_integrity
Create Date: 2026-12-19
"""

import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_model_registry"
down_revision: Union[str, None] = "0002_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = "uq_model_metadata_single_active"
_ABS_PATH_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|/)")


def _should_normalize_artifact_path(path: str) -> bool:
    if not path or not _ABS_PATH_RE.match(path):
        return False
    trimmed = path.rstrip("/\\")
    return trimmed.endswith("artifacts")


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Deduplicate active=1 rows, keeping only the highest id active.
    active_before = bind.execute(
        sa.text("SELECT COUNT(*) FROM model_metadata WHERE active = 1")
    ).scalar() or 0
    if active_before > 1:
        keep_id = bind.execute(
            sa.text("SELECT MAX(id) FROM model_metadata WHERE active = 1")
        ).scalar()
        bind.execute(
            sa.text("UPDATE model_metadata SET active = 0 WHERE active = 1 AND id != :keep_id"),
            {"keep_id": keep_id},
        )
    active_after = bind.execute(
        sa.text("SELECT COUNT(*) FROM model_metadata WHERE active = 1")
    ).scalar() or 0
    print(f"0003_model_registry: active rows before={active_before}, after={active_after}")

    # 2. Normalize absolute artifact_path values ending in 'artifacts' to 'app/ml/artifacts'.
    rows = bind.execute(sa.text("SELECT id, artifact_path FROM model_metadata")).fetchall()
    normalized_count = 0
    for row_id, artifact_path in rows:
        if _should_normalize_artifact_path(artifact_path):
            bind.execute(
                sa.text("UPDATE model_metadata SET artifact_path = 'app/ml/artifacts' WHERE id = :id"),
                {"id": row_id},
            )
            normalized_count += 1
    print(f"0003_model_registry: artifact_path normalized={normalized_count}")

    # 3. Create partial unique index guaranteeing at most one active row.
    op.create_index(
        INDEX_NAME,
        "model_metadata",
        ["active"],
        unique=True,
        sqlite_where=sa.text("active = 1"),
        postgresql_where=sa.text("active = true"),
    )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="model_metadata")
