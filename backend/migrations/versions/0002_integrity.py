"""Add FK cascade, CHECK constraints, and split detection_events.rule_id into rule_code/model_version.

Revision ID: 0002_integrity
Revises: 0001_baseline
Create Date: 2026-12-19
"""

import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_integrity"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

LEGACY_ML_SENTINEL = "bypassed_by_rule_layer"

CHECK_SPECS = [
    ("prompt_records", "decision", ("ALLOW", "BLOCK", "REVIEW")),
    ("prompt_records", "detected_by", ("RULE_ENGINE", "ML_CLASSIFIER", "BOTH", "SESSION", "NONE")),
    ("detection_events", "detection_layer", ("RULE_ENGINE", "ML_CLASSIFIER", "SESSION")),
    ("users", "role", ("admin", "analyst", "viewer")),
    ("detection_rules", "severity", ("LOW", "MEDIUM", "HIGH", "CRITICAL")),
]


def _validate_checks(bind) -> None:
    violations = []
    for table, col, allowed in CHECK_SPECS:
        in_list = ", ".join(f"'{v}'" for v in allowed)
        bad_rows = bind.execute(
            sa.text(
                f"SELECT DISTINCT {col}, COUNT(*) FROM {table} "
                f"WHERE {col} IS NULL OR {col} NOT IN ({in_list}) "
                f"GROUP BY {col}"
            )
        ).fetchall()
        if bad_rows:
            details = ", ".join(f"{val!r} (count={cnt})" for val, cnt in bad_rows)
            violations.append(f"{table}.{col}: allowed={allowed}, bad values: {details}")

    if violations:
        raise RuntimeError(
            "Pre-migration CHECK validation failed; aborting without deleting rows:\n  - "
            + "\n  - ".join(violations)
        )


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Remove orphan detection_events (audit rows without a parent prompt_record).
    orphan_count = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM detection_events "
            "WHERE request_id NOT IN (SELECT request_id FROM prompt_records)"
        )
    ).scalar() or 0
    logger.info("0002_integrity: orphan detection_events found=%d", orphan_count)
    print(f"0002_integrity: orphan detection_events deleted={orphan_count}")
    if orphan_count > 0:
        bind.execute(
            sa.text(
                "DELETE FROM detection_events "
                "WHERE request_id NOT IN (SELECT request_id FROM prompt_records)"
            )
        )

    # 2. Pre-validate every CHECK constraint against existing rows.
    _validate_checks(bind)

    # 3. Add split attribution columns on detection_events.
    op.add_column("detection_events", sa.Column("rule_code", sa.String(length=64), nullable=True))
    op.add_column("detection_events", sa.Column("model_version", sa.String(length=64), nullable=True))

    # 4. Backfill rule_code / model_version and clear only the legacy sentinel in rule_id.
    bind.execute(
        sa.text(
            "UPDATE detection_events "
            "SET rule_code = rule_id "
            "WHERE detection_layer = 'RULE_ENGINE'"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE detection_events "
            "SET model_version = rule_id "
            "WHERE detection_layer = 'ML_CLASSIFIER' "
            "AND rule_id IS NOT NULL "
            "AND rule_id != :sentinel"
        ),
        {"sentinel": LEGACY_ML_SENTINEL},
    )
    bind.execute(
        sa.text(
            "UPDATE detection_events "
            "SET rule_code = NULL, model_version = NULL "
            "WHERE detection_layer = 'SESSION'"
        )
    )
    bind.execute(
        sa.text("UPDATE detection_events SET rule_id = NULL WHERE rule_id = :sentinel"),
        {"sentinel": LEGACY_ML_SENTINEL},
    )

    # 5. Apply FK cascade and named CHECK constraints via batch recreation on SQLite.
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("prompt_records", recreate=recreate_mode) as batch_op:
        batch_op.create_check_constraint(
            "ck_prompt_records_decision",
            "decision IN ('ALLOW', 'BLOCK', 'REVIEW')",
        )
        batch_op.create_check_constraint(
            "ck_prompt_records_detected_by",
            "detected_by IN ('RULE_ENGINE', 'ML_CLASSIFIER', 'BOTH', 'SESSION', 'NONE')",
        )

    with op.batch_alter_table("detection_events", recreate=recreate_mode) as batch_op:
        batch_op.create_foreign_key(
            "fk_detection_events_request_id",
            "prompt_records",
            ["request_id"],
            ["request_id"],
            ondelete="CASCADE",
        )
        batch_op.create_check_constraint(
            "ck_detection_events_layer",
            "detection_layer IN ('RULE_ENGINE', 'ML_CLASSIFIER', 'SESSION')",
        )

    with op.batch_alter_table("users", recreate=recreate_mode) as batch_op:
        batch_op.create_check_constraint(
            "ck_users_role",
            "role IN ('admin', 'analyst', 'viewer')",
        )

    with op.batch_alter_table("detection_rules", recreate=recreate_mode) as batch_op:
        batch_op.create_check_constraint(
            "ck_detection_rules_severity",
            "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("detection_rules", recreate=recreate_mode) as batch_op:
        batch_op.drop_constraint("ck_detection_rules_severity", type_="check")

    with op.batch_alter_table("users", recreate=recreate_mode) as batch_op:
        batch_op.drop_constraint("ck_users_role", type_="check")

    with op.batch_alter_table("detection_events", recreate=recreate_mode) as batch_op:
        batch_op.drop_constraint("ck_detection_events_layer", type_="check")
        batch_op.drop_constraint("fk_detection_events_request_id", type_="foreignkey")
        batch_op.drop_column("model_version")
        batch_op.drop_column("rule_code")

    with op.batch_alter_table("prompt_records", recreate=recreate_mode) as batch_op:
        batch_op.drop_constraint("ck_prompt_records_detected_by", type_="check")
        batch_op.drop_constraint("ck_prompt_records_decision", type_="check")
