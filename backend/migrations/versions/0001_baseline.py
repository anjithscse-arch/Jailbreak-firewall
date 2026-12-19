"""Baseline schema matching current PI_fireWall ORM models and live firewall.db.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dataset_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("class_distribution", sa.Text(), nullable=False),
        sa.Column("validation_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_dataset_records_id", "dataset_records", ["id"], unique=False)

    op.create_table(
        "detection_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=True),
        sa.Column("detection_layer", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("matched_text_hash", sa.String(length=64), nullable=True),
        sa.Column("matched_text_redacted", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_detection_events_id", "detection_events", ["id"], unique=False)
    op.create_index("ix_detection_events_request_id", "detection_events", ["request_id"], unique=False)

    op.create_table(
        "detection_rules",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rule_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("pattern_type", sa.String(length=32), nullable=False),
        sa.Column("pattern", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("calibrated_precision", sa.Float(), nullable=True),
        sa.Column("train_attack_hits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("train_benign_hits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("case_sensitive", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_detection_rules_category", "detection_rules", ["category"], unique=False)
    op.create_index("ix_detection_rules_enabled", "detection_rules", ["enabled"], unique=False)
    op.create_index("ix_detection_rules_id", "detection_rules", ["id"], unique=False)
    op.create_index("ix_detection_rules_rule_code", "detection_rules", ["rule_code"], unique=True)

    op.create_table(
        "model_metadata",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_type", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column("precision", sa.Float(), nullable=True),
        sa.Column("recall", sa.Float(), nullable=True),
        sa.Column("f1_score", sa.Float(), nullable=True),
        sa.Column("trained_at", sa.DateTime(), nullable=False),
        sa.Column("artifact_path", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version"),
    )
    op.create_index("ix_model_metadata_id", "model_metadata", ["id"], unique=False)

    op.create_table(
        "prompt_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("conversation_id", sa.String(length=64), nullable=True),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("original_prompt_hash", sa.String(length=64), nullable=False),
        sa.Column("redacted_prompt", sa.Text(), nullable=False),
        sa.Column("prompt_length", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("attack_category", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("detected_by", sa.String(length=32), nullable=False),
        sa.Column("processing_time_ms", sa.Float(), nullable=False),
        sa.Column("llm_provider", sa.String(length=32), nullable=True),
        sa.Column("llm_model", sa.String(length=64), nullable=True),
        sa.Column("llm_called", sa.Boolean(), nullable=False),
        sa.Column("llm_response", sa.Text(), nullable=True),
        sa.Column("turn_suspicion", sa.Float(), nullable=True),
        sa.Column("session_risk", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_prompt_records_attack_category", "prompt_records", ["attack_category"], unique=False)
    op.create_index("ix_prompt_records_conversation_id", "prompt_records", ["conversation_id"], unique=False)
    op.create_index("ix_prompt_records_created_at", "prompt_records", ["created_at"], unique=False)
    op.create_index("ix_prompt_records_decision", "prompt_records", ["decision"], unique=False)
    op.create_index("ix_prompt_records_detected_by", "prompt_records", ["detected_by"], unique=False)
    op.create_index("ix_prompt_records_id", "prompt_records", ["id"], unique=False)
    op.create_index("ix_prompt_records_original_prompt_hash", "prompt_records", ["original_prompt_hash"], unique=False)
    op.create_index("ix_prompt_records_request_id", "prompt_records", ["request_id"], unique=True)
    op.create_index("ix_prompt_records_user_id", "prompt_records", ["user_id"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_id", "users", ["id"], unique=False)
    op.create_index("ix_users_username", "users", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")

    op.drop_index("ix_prompt_records_user_id", table_name="prompt_records")
    op.drop_index("ix_prompt_records_request_id", table_name="prompt_records")
    op.drop_index("ix_prompt_records_original_prompt_hash", table_name="prompt_records")
    op.drop_index("ix_prompt_records_id", table_name="prompt_records")
    op.drop_index("ix_prompt_records_detected_by", table_name="prompt_records")
    op.drop_index("ix_prompt_records_decision", table_name="prompt_records")
    op.drop_index("ix_prompt_records_created_at", table_name="prompt_records")
    op.drop_index("ix_prompt_records_conversation_id", table_name="prompt_records")
    op.drop_index("ix_prompt_records_attack_category", table_name="prompt_records")
    op.drop_table("prompt_records")

    op.drop_index("ix_model_metadata_id", table_name="model_metadata")
    op.drop_table("model_metadata")

    op.drop_index("ix_detection_rules_rule_code", table_name="detection_rules")
    op.drop_index("ix_detection_rules_id", table_name="detection_rules")
    op.drop_index("ix_detection_rules_enabled", table_name="detection_rules")
    op.drop_index("ix_detection_rules_category", table_name="detection_rules")
    op.drop_table("detection_rules")

    op.drop_index("ix_detection_events_request_id", table_name="detection_events")
    op.drop_index("ix_detection_events_id", table_name="detection_events")
    op.drop_table("detection_events")

    op.drop_index("ix_dataset_records_id", table_name="dataset_records")
    op.drop_table("dataset_records")
