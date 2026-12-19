"""DetectionEvent database model."""

from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.db_types import UTCDateTime


class DetectionEvent(Base):
    """Specific rule match, ML detection, or session escalation event associated with a request."""
    __tablename__ = "detection_events"
    __table_args__ = (
        CheckConstraint(
            "detection_layer IN ('RULE_ENGINE', 'ML_CLASSIFIER', 'SESSION')",
            name="ck_detection_events_layer",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    request_id = Column(
        String(64),
        ForeignKey("prompt_records.request_id", ondelete="CASCADE", name="fk_detection_events_request_id"),
        index=True,
        nullable=False,
    )
    # DEPRECATED compatibility column; use rule_code (RULE_ENGINE) or model_version (ML_CLASSIFIER).
    rule_id = Column(String(64), nullable=True)
    rule_code = Column(String(64), nullable=True)
    model_version = Column(String(64), nullable=True)
    detection_layer = Column(String(32), nullable=False)  # RULE_ENGINE | ML_CLASSIFIER | SESSION
    category = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)  # LOW, MEDIUM, HIGH, CRITICAL, INFO
    confidence = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    matched_text_hash = Column(String(64), nullable=True)
    matched_text_redacted = Column(String(255), nullable=True)
    created_at = Column(UTCDateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    record = relationship(
        "PromptRecord",
        back_populates="events",
        primaryjoin="DetectionEvent.request_id == PromptRecord.request_id",
    )
