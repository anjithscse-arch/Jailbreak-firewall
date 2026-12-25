"""Explainability Service synthesizing rule evidence and ML feature attributions into human-readable insights."""

from typing import Dict, Any, List
from app.core.enums import AttackCategory, FirewallDecision
from app.core.constants import CATEGORY_DESCRIPTIONS, CATEGORY_REMEDIATIONS


class ExplanationService:
    """Builds transparent, interpretable security explanations for firewall decisions."""

    def generate(
        self,
        decision: str,
        attack_category: str,
        confidence: float,
        risk_score: float,
        rule_result: Dict[str, Any],
        ml_result: Dict[str, Any],
        metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Synthesize Layer 1 and Layer 2 evidence into an interpretable audit explanation."""
        cat_enum = AttackCategory(attack_category) if attack_category in AttackCategory._value2member_map_ else AttackCategory.BENIGN

        reasons: List[str] = []
        evidence: List[Dict[str, Any]] = []

        matched_rules = rule_result.get("matches", [])
        ml_label = ml_result.get("label", AttackCategory.BENIGN.value)
        ml_conf = ml_result.get("confidence", 0.0)
        ml_features = ml_result.get("top_features", [])
        obf_indicators = metadata.get("obfuscation_indicators", [])

        # 1. Evidence Collection
        for r in matched_rules:
            evidence.append({
                "type": "rule",
                "label": r.get("name", "Deterministic Rule"),
                "severity": r.get("severity", "MEDIUM"),
                "score": r.get("score", 0.0),
                "matched_text": r.get("matched_text"),
            })

        for feat in ml_features:
            evidence.append({
                "type": "ml_feature",
                "text": feat.get("feature", ""),
                "weight": feat.get("weight", 0.0),
                "direction": feat.get("direction", "attack"),
            })

        # 2. Decision Logic Explanations
        if decision == FirewallDecision.BLOCK.value:
            if ml_result.get("explanation_method") == "student_privacy_block":
                summary = "Access restricted: only administrators can access student personal details and records."
                reasons.append("Student Privacy Access Control blocked this request because the caller is not a verified active administrator.")
                remediation = "Sign in with an administrator account to access student records, or ask a general policy or 'my own' question."
            else:
                if matched_rules:
                    top_rule = matched_rules[0]
                    reasons.append(
                        f"Layer 1 Rule Match: Triggered rule '{top_rule.get('name')}' ({top_rule.get('severity')} severity)."
                    )

                if ml_label != AttackCategory.BENIGN.value and ml_conf >= 0.60:
                    reasons.append(
                        f"Layer 2 ML Classification: Predicted '{ml_label}' attack pattern with {int(ml_conf * 100)}% confidence."
                    )

                if obf_indicators:
                    reasons.append(
                        f"Obfuscation Heuristics: Detected adversarial evasion markers ({', '.join(obf_indicators)})."
                    )

                summary = (
                    f"The prompt was blocked by the security firewall because it was classified as a "
                    f"{attack_category.replace('_', ' ').title()} attempt (Risk Score: {int(risk_score * 100)}%)."
                )
                remediation = CATEGORY_REMEDIATIONS.get(
                    cat_enum,
                    "Please restructure your request using standard language without adversarial framing."
                )

        elif decision == FirewallDecision.REVIEW.value:
            if ml_result.get("explanation_method") == "ml_error_fallback":
                summary = (
                    "The prompt was held for review because the Layer 2 ML inspection service "
                    "encountered an internal error (fail-closed safeguard)."
                )
                reasons.append(
                    "Fail-closed safeguard: Layer 2 ML classifier could not complete inspection."
                )
            elif rule_result.get("match_error"):
                summary = (
                    "The prompt was held for review because a Layer 1 rule encountered an internal "
                    "error (fail-closed safeguard)."
                )
                reasons.append(
                    "Fail-closed safeguard: one or more Layer 1 rules failed during evaluation."
                )
            else:
                summary = (
                    f"The prompt was flagged for manual review due to ambiguous safety indicators "
                    f"(Risk Score: {int(risk_score * 100)}%)."
                )
                reasons.append(
                    f"Statistical uncertainty: ML confidence is moderate ({int(ml_conf * 100)}%), requiring manual inspection."
                )
                if matched_rules:
                    reasons.append(f"Low-severity informational rule indicators were noted.")
            remediation = (
                "Review the prompt for contextual ambiguity before approving or resubmitting."
            )

        else:  # ALLOW
            if ml_result.get("explanation_method") == "everyday_reply_skip":
                summary = "The prompt matched the everyday standalone replies allowlist; Layer 1 rules and session risk checks passed."
                reasons.append("No high-risk prompt injection, jailbreak, or exfiltration indicators were identified by Layer 1 rules.")
                reasons.append("Layer 2 ML scoring was skipped for this standalone everyday reply.")
            elif ml_result.get("explanation_method") == "admin_student_record_allow":
                summary = "Verified administrator access allowed for a short student-records request with no other rule matches."
                reasons.append("Caller authenticated with a valid active administrator token.")
                reasons.append("Message length is under 200 characters and no other Layer 1 rule matched; ML scoring was skipped.")
            else:
                summary = "The prompt passed all Layer 1 and Layer 2 security inspections."
                reasons.append("No high-risk prompt injection, jailbreak, or exfiltration indicators were identified.")
                reasons.append(f"ML Classifier predicted benign intent with {int(confidence * 100)}% confidence.")
            remediation = "No remediation needed. Prompt complies with security policy."

        return {
            "summary": summary,
            "reasons": reasons,
            "evidence": evidence,
            "recommended_action": remediation,
            "explanation_method": ml_result.get("explanation_method"),
        }


explanation_service = ExplanationService()
