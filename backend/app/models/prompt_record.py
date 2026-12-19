"""PromptRecord audit log model."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Column, Float, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.db_types import UTCDateTime


class PromptRecord(Base):
    """Audit log record for processed prompts."""
    __tablename__ = "prompt_records"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('ALLOW', 'BLOCK', 'REVIEW')",
            name="ck_prompt_records_decision",
        ),
        CheckConstraint(
            "detected_by IN ('RULE_ENGINE', 'ML_CLASSIFIER', 'BOTH', 'SESSION', 'NONE')",
            name="ck_prompt_records_detected_by",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    request_id = Column(String(64), unique=True, index=True, nullable=False)
    conversation_id = Column(String(64), index=True, nullable=True)
    user_id = Column(String(64), index=True, nullable=True)
    original_prompt_hash = Column(String(64), index=True, nullable=False)
    redacted_prompt = Column(Text, nullable=False)
    prompt_length = Column(Integer, nullable=False)
    decision = Column(String(16), index=True, nullable=False)  # ALLOW, BLOCK, REVIEW
    attack_category = Column(String(64), index=True, nullable=False)
    confidence = Column(Float, nullable=False)
    risk_score = Column(Float, nullable=False)
    detected_by = Column(String(32), index=True, nullable=False)  # RULE_ENGINE, ML_CLASSIFIER, BOTH, SESSION, NONE
    processing_time_ms = Column(Float, nullable=False)
    llm_provider = Column(String(32), nullable=True)
    llm_model = Column(String(64), nullable=True)
    llm_called = Column(Boolean, default=False, nullable=False)
    llm_response = Column(Text, nullable=True)
    turn_suspicion = Column(Float, nullable=True)  # this turn alone: p_attack or blocking-rule score
    session_risk = Column(Float, nullable=True)    # accumulated multi-turn risk at this turn
    created_at = Column(UTCDateTime, default=lambda: datetime.now(timezone.utc), index=True, nullable=False)

    events = relationship(
        "DetectionEvent",
        back_populates="record",
        primaryjoin="PromptRecord.request_id == DetectionEvent.request_id",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DetectionEvent.id",
        lazy="select",
    )
