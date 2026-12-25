"""Rule scoring and aggregation engine."""

from typing import List, Dict, Any
from app.config import settings
from app.core.enums import RuleSeverity, AttackCategory


class RuleScorer:
    """Aggregates rule matches, computes composite threat score, and determines early-exit blocking."""

    def __init__(self, block_threshold: float = settings.RULE_BLOCK_THRESHOLD):
        self.block_threshold = block_threshold

    def aggregate(
        self,
        matches: List[Dict[str, Any]],
        execution_time_ms: float
    ) -> Dict[str, Any]:
        """Aggregate individual rule matches into a consolidated Layer 1 verdict."""
        if not matches:
            return {
                "matches": [],
                "max_score": 0.0,
                "top_category": AttackCategory.BENIGN.value,
                "is_blocking": False,
                "review_signal": False,
                "timed_out": False,
                "match_error": False,
                "matched_count": 0,
                "execution_time_ms": execution_time_ms,
            }

        # Determine highest severity match and separate calibrated blocking matches from review signals
        max_score = 0.0
        top_category = AttackCategory.BENIGN.value
        has_blocking_rule = False
        max_blocking_score = 0.0

        # Category frequency count for multi-match consensus
        category_scores: Dict[str, float] = {}

        for match in matches:
            score = match.get("score", 0.0)
            sev = match.get("severity", RuleSeverity.LOW.value)
            cat = match.get("category", AttackCategory.DIRECT_PROMPT_INJECTION.value)
            can_block = bool(match.get("can_block", False))

            if score > max_score:
                max_score = score
                top_category = cat

            category_scores[cat] = category_scores.get(cat, 0.0) + score

            if can_block:
                if score > max_blocking_score:
                    max_blocking_score = score
                if score >= self.block_threshold or sev in (RuleSeverity.CRITICAL.value, RuleSeverity.HIGH.value):
                    has_blocking_rule = True

        # Sort matches by score descending
        sorted_matches = sorted(matches, key=lambda x: x["score"], reverse=True)

        # Only calibrated high-precision or allowlisted expert rules may block alone
        is_blocking = has_blocking_rule or (max_blocking_score >= self.block_threshold)
        timed_out = any(bool(m.get("timed_out", False)) for m in matches)
        match_error = any(bool(m.get("match_error", False)) for m in matches)
        review_signal = (not is_blocking) and (len(matches) > 0)

        return {
            "matches": sorted_matches,
            "max_score": round(max_score, 3),
            "top_category": top_category,
            "is_blocking": is_blocking,
            "review_signal": review_signal,
            "timed_out": timed_out,
            "match_error": match_error,
            "matched_count": len(matches),
            "execution_time_ms": round(execution_time_ms, 2),
        }
