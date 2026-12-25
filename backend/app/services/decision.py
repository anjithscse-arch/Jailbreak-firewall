"""Unified firewall decision function shared by live inference and offline evaluation."""

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Union

from app.config import settings
from app.core.constants import OBFUSCATION_BONUS
from app.core.enums import AttackCategory, DetectionLayer, FirewallDecision


@dataclass(frozen=True)
class DecisionThresholds:
    """Configuration thresholds controlling firewall verdict logic."""

    block_threshold: float = settings.DEFAULT_ML_THRESHOLD
    review_threshold: float = settings.REVIEW_THRESHOLD
    secure_mode: bool = settings.SECURE_MODE


def compute_p_attack(ml_result: Mapping[str, Any]) -> float:
    """Return attack probability from binary P(attack) or sum of non-BENIGN class probabilities.

    Never uses ``1 - confidence`` of a BENIGN prediction as a synthetic score.
    """
    if "p_attack" in ml_result and ml_result["p_attack"] is not None:
        return min(1.0, max(0.0, float(ml_result["p_attack"])))

    probs = ml_result.get("probabilities") or {}
    if probs:
        non_benign_sum = sum(
            float(prob)
            for cls_name, prob in probs.items()
            if cls_name != AttackCategory.BENIGN.value
        )
        return min(1.0, max(0.0, non_benign_sum))

    label = ml_result.get("label")
    if label and label != AttackCategory.BENIGN.value:
        return min(1.0, max(0.0, float(ml_result.get("confidence", 0.0))))
    return 0.0


def decide(
    rule_result: Mapping[str, Any],
    p_attack: float,
    obfuscation_count: int = 0,
    thresholds: Optional[Union[DecisionThresholds, Mapping[str, Any]]] = None,
    session_risk: float = 0.0,
    ml_error: bool = False,
) -> Dict[str, Any]:
    """Combine Layer 1 rule result and Layer 2 attack probability into a final verdict.

    ``session_risk`` (0.0 by default) is the multi-turn risk accumulated over the conversation.
    It can only escalate a verdict (ALLOW -> REVIEW/BLOCK, REVIEW -> BLOCK), using the same
    review/block thresholds as single-turn decisions.

    Returns a dictionary with keys ``decision``, ``risk_score``, ``detected_by`` and
    ``session_escalated``.
    """
    if thresholds is None:
        block_threshold = settings.DEFAULT_ML_THRESHOLD
        review_threshold = settings.REVIEW_THRESHOLD
        secure_mode = settings.SECURE_MODE
    elif isinstance(thresholds, DecisionThresholds):
        block_threshold = float(thresholds.block_threshold)
        review_threshold = float(thresholds.review_threshold)
        secure_mode = bool(thresholds.secure_mode)
    else:
        block_threshold = float(thresholds.get("block_threshold", settings.DEFAULT_ML_THRESHOLD))
        review_threshold = float(thresholds.get("review_threshold", settings.REVIEW_THRESHOLD))
        secure_mode = bool(thresholds.get("secure_mode", settings.SECURE_MODE))

    p_attack_clamped = min(1.0, max(0.0, float(p_attack)))
    session_risk_clamped = min(1.0, max(0.0, float(session_risk)))
    is_rule_blocking = bool(rule_result.get("is_blocking", False))
    has_rule_timeout = bool(rule_result.get("timed_out", False)) or any(
        bool(m.get("timed_out", False)) for m in rule_result.get("matches", [])
    )
    has_rule_error = bool(rule_result.get("match_error", False)) or any(
        bool(m.get("match_error", False)) for m in rule_result.get("matches", [])
    )
    rule_score = float(rule_result.get("max_score", 0.0))

    obf_bonus = OBFUSCATION_BONUS if obfuscation_count > 0 else 0.0
    risk_score = round(min(1.0, max(rule_score, p_attack_clamped) + obf_bonus), 4)

    if is_rule_blocking or p_attack_clamped >= block_threshold:
        decision = FirewallDecision.BLOCK.value
    elif p_attack_clamped >= review_threshold or has_rule_timeout or has_rule_error or ml_error:
        decision = (
            FirewallDecision.BLOCK.value if secure_mode else FirewallDecision.REVIEW.value
        )
    else:
        decision = FirewallDecision.ALLOW.value

    has_rule = is_rule_blocking or len(rule_result.get("matches", [])) > 0
    ml_flag_threshold = min(block_threshold, review_threshold)
    has_ml = p_attack_clamped >= ml_flag_threshold or bool(ml_error)

    if has_rule and has_ml:
        detected_by = DetectionLayer.BOTH.value
    elif has_rule:
        detected_by = DetectionLayer.RULE_ENGINE.value
    elif has_ml:
        detected_by = DetectionLayer.ML_CLASSIFIER.value
    else:
        detected_by = DetectionLayer.NONE.value

    # Multi-turn escalation: session risk can only make the verdict stricter.
    session_escalated = False
    if session_risk_clamped >= block_threshold and decision != FirewallDecision.BLOCK.value:
        decision = FirewallDecision.BLOCK.value
        session_escalated = True
    elif session_risk_clamped >= review_threshold and decision == FirewallDecision.ALLOW.value:
        decision = (
            FirewallDecision.BLOCK.value if secure_mode else FirewallDecision.REVIEW.value
        )
        session_escalated = True

    if session_escalated:
        risk_score = round(max(risk_score, session_risk_clamped), 4)
        if detected_by == DetectionLayer.NONE.value:
            detected_by = DetectionLayer.SESSION.value

    # Guarantee non-NONE attribution whenever a prompt is blocked
    if decision == FirewallDecision.BLOCK.value and detected_by == DetectionLayer.NONE.value:
        detected_by = DetectionLayer.ML_CLASSIFIER.value

    return {
        "decision": decision,
        "risk_score": risk_score,
        "detected_by": detected_by,
        "session_escalated": session_escalated,
    }
