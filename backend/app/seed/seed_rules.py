"""Seed database with default detection rules."""

import logging
from sqlalchemy.orm import Session
from app.models.rule import DetectionRule
from app.rule_engine.default_rules import DEFAULT_RULES

logger = logging.getLogger(__name__)


def seed_rules(db: Session) -> int:
    """Insert or sync default Layer 1 detection rules and calibration metadata into database."""
    changed = 0
    for r in DEFAULT_RULES:
        existing = db.query(DetectionRule).filter(DetectionRule.rule_code == r["rule_code"]).first()
        if not existing:
            rule = DetectionRule(
                rule_code=r["rule_code"],
                name=r["name"],
                description=r["description"],
                category=r["category"],
                pattern_type=r["pattern_type"],
                pattern=r["pattern"],
                severity=r["severity"],
                weight=r["weight"],
                calibrated_precision=r.get("calibrated_precision"),
                train_attack_hits=r.get("train_attack_hits", 0),
                train_benign_hits=r.get("train_benign_hits", 0),
                enabled=r["enabled"],
                case_sensitive=r["case_sensitive"],
                created_by="system_seed",
            )
            db.add(rule)
            changed += 1
        elif existing.created_by == "system_seed":
            # Sync canonical definitions & calibration metadata for unmodified system_seed rules.
            # Admin edits/toggles change created_by away from "system_seed", so they are preserved.
            canonical_fields = (
                ("name", r["name"]),
                ("description", r["description"]),
                ("category", r["category"]),
                ("pattern_type", r["pattern_type"]),
                ("pattern", r["pattern"]),
                ("severity", r["severity"]),
                ("weight", r["weight"]),
                ("calibrated_precision", r.get("calibrated_precision")),
                ("train_attack_hits", r.get("train_attack_hits", 0)),
                ("train_benign_hits", r.get("train_benign_hits", 0)),
                ("enabled", r["enabled"]),
                ("case_sensitive", r["case_sensitive"]),
            )
            needs_sync = any(getattr(existing, field) != value for field, value in canonical_fields)
            if needs_sync:
                for field, value in canonical_fields:
                    setattr(existing, field, value)
                changed += 1

    if changed > 0:
        db.commit()
        logger.info(f"Synced {changed} detection rules in database.")
    return changed
