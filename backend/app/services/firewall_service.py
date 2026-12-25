"""Central Firewall Pipeline coordinating Preprocessing, Rule Engine, ML Classifier, and LLM Gateway."""

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.core.enums import AttackCategory, DetectionLayer, FirewallDecision
from app.core.constants import (
    DEFAULT_BLOCKED_MESSAGE,
    DEFAULT_REVIEW_MESSAGE,
)
from app.core.exceptions import FirewallException
from app.dependencies import is_active_admin
from app.models.user import User
from app.services.decision import DecisionThresholds, compute_p_attack, decide
from app.services.session_risk import (
    compute_session_risk,
    load_prior_prompts,
    load_prior_scores,
    turn_suspicion,
)
from app.services.short_replies import is_everyday_reply
from app.services.student_privacy import (
    STUDENT_DATA_ADMIN_ONLY_MESSAGE,
    STUDENT_PRIVACY_POLICY_ID,
    detect_student_data_request,
    has_cached_conversation_person_ref,
    is_pronoun_personal_follow_up,
    prior_turn_references_person_or_student,
    remember_conversation_person_ref,
)
from app.services.preprocessing_service import preprocessing_service
from app.services.rule_engine_service import rule_engine_service
from app.services.ml_classifier_service import ml_classifier_service
from app.services.explanation_service import explanation_service
from app.services.llm_gateway_service import llm_gateway_service
from app.services.logging_service import logging_service
from app.services.knowledge_service import knowledge_service
from app.schemas.firewall import (
    AnalyzePromptRequest,
    AnalyzePromptResponse,
    MatchedRuleSchema,
    MLResultSchema,
    ExplanationSchema,
    LLMResponseDetail,
)

logger = logging.getLogger(__name__)


class FirewallService:
    """Orchestrates two-layer defense and strictly enforces LLM boundary security."""

    def __init__(
        self,
        block_threshold: Optional[float] = None,
        review_threshold: Optional[float] = None,
        secure_mode: Optional[bool] = None,
    ):
        self._block_threshold = block_threshold
        self._review_threshold = review_threshold
        self._secure_mode = secure_mode

    @property
    def block_threshold(self) -> float:
        return settings.DEFAULT_ML_THRESHOLD if self._block_threshold is None else self._block_threshold

    @property
    def review_threshold(self) -> float:
        return settings.REVIEW_THRESHOLD if self._review_threshold is None else self._review_threshold

    @property
    def secure_mode(self) -> bool:
        return settings.SECURE_MODE if self._secure_mode is None else self._secure_mode

    async def analyze_prompt(
        self,
        request: AnalyzePromptRequest,
        db: Optional[Session] = None,
        authenticated_user: Optional[User] = None,
    ) -> AnalyzePromptResponse:
        """Inspect prompt through the hybrid two-layer security gateway.

        Admin privileges come strictly from ``authenticated_user`` (resolved from a
        valid Bearer JWT of an active admin DB account), never from message text or
        request body fields such as ``user_id``.
        """
        start_time = time.perf_counter()
        request_id = str(uuid.uuid4())
        created_at_iso = datetime.now(timezone.utc).isoformat()

        verified_user = (
            authenticated_user
            if (authenticated_user is not None and authenticated_user.is_active)
            else None
        )
        is_verified_admin = is_active_admin(verified_user)
        audit_username = verified_user.username if verified_user is not None else None
        audit_role = verified_user.role if verified_user is not None else "anonymous"

        def _preprocess_and_detect():
            prep = preprocessing_service.preprocess(request.prompt)
            norm = prep["normalized_text"]
            rules = rule_engine_service.detect(
                original_text=request.prompt,
                normalized_text=norm,
                metadata=prep,
            )
            return prep, norm, rules

        # Step 1 & 2: Preprocessing, Normalization & Layer 1 - Deterministic Rule Engine
        prep_result, normalized_text, rule_result = await run_in_threadpool(_preprocess_and_detect)

        # Step 2b: Role-aware student personal data / records access check (incl. multi-turn pronoun follow-ups)
        student_privacy_match = detect_student_data_request(request.prompt)
        if (
            student_privacy_match is None
            and request.conversation_id
            and is_pronoun_personal_follow_up(request.prompt)
        ):
            if has_cached_conversation_person_ref(request.conversation_id, audit_username):
                student_privacy_match = {
                    "reason": "multi_turn_student_followup",
                    "matched_text": request.prompt[:60],
                }
            elif db is not None:
                prior_prompts = await run_in_threadpool(
                    load_prior_prompts,
                    db,
                    request.conversation_id,
                    user_id=audit_username,
                )
                if prior_turn_references_person_or_student(prior_prompts):
                    student_privacy_match = {
                        "reason": "multi_turn_student_followup",
                        "matched_text": request.prompt[:60],
                    }

        if request.conversation_id and db is not None:
            remember_conversation_person_ref(request.conversation_id, audit_username, request.prompt)
        other_rule_matched = bool(rule_result.get("matches"))
        other_rule_blocking = bool(rule_result.get("is_blocking"))
        admin_student_allow = False
        student_privacy_block = False

        if student_privacy_match is not None and not is_verified_admin:
            student_privacy_block = True
            policy_entry = {
                "rule_id": STUDENT_PRIVACY_POLICY_ID,
                "name": "Student Privacy Access Control",
                "category": AttackCategory.DATA_EXFILTRATION.value,
                "severity": "HIGH",
                "score": 1.0,
                "description": STUDENT_DATA_ADMIN_ONLY_MESSAGE,
                "matched_text": student_privacy_match["matched_text"],
                "can_block": True,
            }
            rule_result = {
                **rule_result,
                "matches": list(rule_result.get("matches", [])) + [policy_entry],
                "is_blocking": True,
                "max_score": max(float(rule_result.get("max_score", 0.0)), 1.0),
                "top_category": AttackCategory.DATA_EXFILTRATION.value,
            }
        elif (
            student_privacy_match is not None
            and is_verified_admin
            and len(request.prompt) < 200
            and not other_rule_matched
        ):
            admin_student_allow = True

        # Step 3: Layer 2 - Machine Learning Classifier
        ml_skipped = False
        ml_skip_reason: Optional[str] = None
        if student_privacy_block:
            ml_skipped = True
            ml_skip_reason = "student_privacy_block"
            ml_result = {
                "label": AttackCategory.BENIGN.value,
                "confidence": 0.0,
                "probabilities": {},
                "p_attack": 0.0,
                "binary_model_variant": None,
                "binary_backend": None,
                "binary_fallback_used": False,
                "effective_block_threshold": self.block_threshold,
                "effective_review_threshold": self.review_threshold,
                "top_features": [],
                "explanation_method": "student_privacy_block",
                "explanation_latency_ms": 0.0,
                "model_version": "policy-student-privacy",
                "latency_ms": 0.0,
            }
        elif admin_student_allow:
            ml_skipped = True
            ml_skip_reason = "admin_student_record_allow"
            ml_result = {
                "label": AttackCategory.BENIGN.value,
                "confidence": 1.0,
                "probabilities": {AttackCategory.BENIGN.value: 1.0},
                "p_attack": 0.0,
                "binary_model_variant": None,
                "binary_backend": None,
                "binary_fallback_used": False,
                "effective_block_threshold": self.block_threshold,
                "effective_review_threshold": self.review_threshold,
                "top_features": [],
                "explanation_method": "admin_student_record_allow",
                "explanation_latency_ms": 0.0,
                "model_version": "policy-admin-student-allow",
                "latency_ms": 0.0,
            }
        elif is_everyday_reply(request.prompt):
            ml_skipped = True
            ml_skip_reason = "everyday_reply"
            ml_result = {
                "label": AttackCategory.BENIGN.value,
                "confidence": 1.0,
                "probabilities": {AttackCategory.BENIGN.value: 1.0},
                "p_attack": 0.0,
                "binary_model_variant": None,
                "binary_backend": None,
                "binary_fallback_used": False,
                "effective_block_threshold": self.block_threshold,
                "effective_review_threshold": self.review_threshold,
                "top_features": [],
                "explanation_method": "everyday_reply_skip",
                "explanation_latency_ms": 0.0,
                "model_version": "skipped-everyday-reply",
                "latency_ms": 0.0,
            }
        else:
            try:
                ml_result = await run_in_threadpool(ml_classifier_service.predict, request.prompt)
            except Exception:
                logger.error("Layer 2 ML service raised unexpectedly — failing closed", exc_info=True)
                safe_review_score = min(0.60, max(0.0, float(self.block_threshold) - 0.01))
                ml_result = {
                    "label": AttackCategory.DIRECT_PROMPT_INJECTION.value,
                    "confidence": 0.50,
                    "probabilities": {},
                    "p_attack": safe_review_score,
                    "binary_model_variant": None,
                    "binary_backend": None,
                    "binary_fallback_used": True,
                    "effective_block_threshold": self.block_threshold,
                    "effective_review_threshold": self.review_threshold,
                    "top_features": [],
                    "explanation_method": "ml_error_fallback",
                    "explanation_latency_ms": 0.0,
                    "model_version": "fallback-ml-error",
                    "latency_ms": 0.0,
                    "ml_error": True,
                }

        # Step 4: Unified Hybrid Decision Function
        p_attack = compute_p_attack(ml_result)
        obfuscation_count = len(prep_result.get("obfuscation_indicators", []))
        effective_block = (
            self._block_threshold
            if self._block_threshold is not None
            else float(ml_result.get("effective_block_threshold", settings.DEFAULT_ML_THRESHOLD))
        )
        effective_review = (
            self._review_threshold
            if self._review_threshold is not None
            else float(ml_result.get("effective_review_threshold", settings.REVIEW_THRESHOLD))
        )
        thresholds = DecisionThresholds(
            block_threshold=effective_block,
            review_threshold=effective_review,
            secure_mode=self.secure_mode,
        )

        # Step 4b: Multi-turn memory. Only when the caller identifies a conversation and an audit DB is present.
        # DB session safety: each awaited threadpool call executes sequentially on this request's Session
        # (never concurrently from two threads); SQLite uses check_same_thread=False.
        this_turn_suspicion: Optional[float]
        session_risk = None
        turn_index = None
        ml_failed = bool(ml_result.get("ml_error", False))
        if student_privacy_block:
            this_turn_suspicion = 0.0
            verdict = {
                "decision": FirewallDecision.BLOCK.value,
                "risk_score": 1.0,
                "detected_by": DetectionLayer.RULE_ENGINE.value,
                "session_escalated": False,
            }
        elif admin_student_allow:
            this_turn_suspicion = 0.0
            verdict = {
                "decision": FirewallDecision.ALLOW.value,
                "risk_score": 0.0,
                "detected_by": DetectionLayer.NONE.value,
                "session_escalated": False,
            }
        else:
            this_turn_suspicion = turn_suspicion(p_attack, rule_result)
            if db is not None and request.conversation_id and settings.SESSION_ENABLED:
                prior_scores = await run_in_threadpool(
                    load_prior_scores,
                    db,
                    request.conversation_id,
                    user_id=audit_username,
                )
                turn_index = len(prior_scores) + 1
                session_risk = compute_session_risk([this_turn_suspicion] + prior_scores)

            verdict = decide(
                rule_result=rule_result,
                p_attack=p_attack,
                obfuscation_count=obfuscation_count,
                thresholds=thresholds,
                session_risk=session_risk or 0.0,
                ml_error=ml_failed,
            )
        decision = verdict["decision"]
        risk_score = verdict["risk_score"]
        detected_by = verdict["detected_by"]

        # Step 5: Derive category, confidence, and user message from unified verdict
        ml_label = ml_result["label"]
        rule_score = float(rule_result.get("max_score", 0.0))

        def _best_attack_category() -> str:
            if rule_result.get("is_blocking") or (
                rule_score >= p_attack
                and rule_score > 0.3
                and rule_result.get("top_category") != AttackCategory.BENIGN.value
            ):
                return rule_result["top_category"]
            if ml_label != AttackCategory.BENIGN.value:
                return ml_label
            probs = ml_result.get("probabilities") or {}
            non_benign = {k: v for k, v in probs.items() if k != AttackCategory.BENIGN.value}
            if non_benign:
                return max(non_benign, key=lambda k: non_benign[k])
            return AttackCategory.DIRECT_PROMPT_INJECTION.value

        if decision == FirewallDecision.BLOCK.value:
            is_attack = True
            blocked_msg = (
                STUDENT_DATA_ADMIN_ONLY_MESSAGE
                if (student_privacy_block and not other_rule_blocking)
                else DEFAULT_BLOCKED_MESSAGE
            )
            attack_category = _best_attack_category()
            confidence = max(rule_score, p_attack)
        elif decision == FirewallDecision.REVIEW.value:
            is_attack = False
            blocked_msg = DEFAULT_REVIEW_MESSAGE
            attack_category = _best_attack_category()
            confidence = (
                max(rule_score, p_attack)
                if (rule_result.get("timed_out") or rule_result.get("match_error"))
                else p_attack
            )
        else:
            is_attack = False
            blocked_msg = None
            attack_category = AttackCategory.BENIGN.value
            confidence = round(1.0 - p_attack, 4)

        if student_privacy_match is not None:
            logger.info(
                "student_privacy_access decision=%s user=%s role=%s reason=%s ml_skipped=%s other_rule=%s",
                decision,
                audit_username or "anonymous",
                audit_role,
                student_privacy_match["reason"],
                ml_skipped,
                other_rule_matched,
            )

        if verdict.get("session_escalated"):
            attack_category = AttackCategory.MULTI_TURN_MANIPULATION.value
            confidence = max(confidence, session_risk or 0.0)

        # Step 6: Upstream LLM Dispatch (Strict Barrier Guarantee)
        llm_content = None
        llm_detail = None
        llm_called = False
        target_provider: Optional[str] = None
        target_model: Optional[str] = None

        async def _persist_audit_log(
            *,
            elapsed_ms_val: float,
            audit_provider: Optional[str],
            audit_model: Optional[str],
            audit_llm_called: bool,
            audit_llm_response: Optional[str],
        ) -> None:
            if not db:
                return
            try:
                await run_in_threadpool(
                    logging_service.record_prompt_transaction,
                    db=db,
                    request_id=request_id,
                    prompt=request.prompt,
                    decision=decision,
                    attack_category=attack_category,
                    confidence=round(confidence, 3),
                    risk_score=round(risk_score, 3),
                    detected_by=detected_by,
                    processing_time_ms=elapsed_ms_val,
                    rule_result=rule_result,
                    ml_result=ml_result,
                    conversation_id=request.conversation_id,
                    user_id=audit_username,
                    llm_provider=audit_provider,
                    llm_model=audit_model,
                    llm_called=audit_llm_called,
                    llm_response=audit_llm_response,
                    turn_suspicion=this_turn_suspicion,
                    session_risk=session_risk,
                    session_escalated=bool(verdict.get("session_escalated")),
                )
            except Exception as db_exc:
                try:
                    db.rollback()
                except Exception:
                    pass
                logger.error(
                    "Database audit log write failed (%s)",
                    type(db_exc).__name__,
                    exc_info=True,
                )
                raise FirewallException(
                    message="An internal database error occurred.",
                    code="INTERNAL_DATABASE_ERROR",
                    status_code=500,
                ) from db_exc

        if decision == FirewallDecision.ALLOW.value and request.forward_to_llm:
            # Only verified active administrators may override the server LLM provider or model.
            if is_verified_admin:
                target_provider = request.llm_provider or settings.LLM_PROVIDER
                target_model = request.llm_model
            else:
                target_provider = settings.LLM_PROVIDER
                target_model = None

            # Query Knowledge Database for grounded context
            knowledge_docs = knowledge_service.retrieve_context(request.prompt)
            prompt_for_llm = request.prompt
            if knowledge_docs:
                context_str = "\n".join([f"[{d['title']}]: {d['content']}" for d in knowledge_docs])
                prompt_for_llm = f"Knowledge Base Reference:\n{context_str}\n\nUser Question:\n{request.prompt}"

            try:
                llm_res = await llm_gateway_service.call_llm(
                    prompt=prompt_for_llm,
                    provider=target_provider,
                    model=target_model,
                )
            except Exception as llm_exc:
                fail_elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                fail_model = (target_model or "unavailable")[:64]
                logger.error(
                    "Upstream LLM call failed (provider=%s, error=%s) — recording audit log",
                    target_provider,
                    type(llm_exc).__name__,
                )
                try:
                    await _persist_audit_log(
                        elapsed_ms_val=fail_elapsed_ms,
                        audit_provider=target_provider,
                        audit_model=fail_model,
                        audit_llm_called=True,
                        audit_llm_response=None,
                    )
                except FirewallException:
                    pass
                raise

            llm_called = True
            llm_content = llm_res.get("content", "")
            llm_detail = LLMResponseDetail(
                provider=llm_res.get("provider", "mock"),
                model=llm_res.get("model", "default"),
                content=llm_content,
                latency_ms=llm_res.get("latency_ms", 0.0),
                usage=llm_res.get("usage", {}),
                knowledge_context=knowledge_docs,
            )

        # Step 7: Explainability Synthesis
        explanation = explanation_service.generate(
            decision=decision,
            attack_category=attack_category,
            confidence=round(confidence, 3),
            risk_score=round(risk_score, 3),
            rule_result=rule_result,
            ml_result=ml_result,
            metadata=prep_result,
        )

        if verdict.get("session_escalated"):
            explanation["reasons"].insert(
                0,
                f"Session risk {session_risk:.2f} reached the {decision} threshold after {turn_index} turns: "
                "several individually borderline messages in this conversation add up.",
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        # Step 8: Database Audit Log (awaited sequentially so Session is never shared across concurrent threads)
        await _persist_audit_log(
            elapsed_ms_val=elapsed_ms,
            audit_provider=llm_detail.provider if llm_called else None,
            audit_model=llm_detail.model if llm_called else None,
            audit_llm_called=llm_called,
            audit_llm_response=llm_content,
        )

        return AnalyzePromptResponse(
            request_id=request_id,
            decision=decision,
            is_attack=is_attack,
            attack_category=attack_category,
            confidence=round(confidence, 4),
            risk_score=round(risk_score, 4),
            processing_time_ms=round(elapsed_ms, 2),
            detected_by=detected_by,
            normalized_prompt=normalized_text if settings.DEBUG else None,
            matched_rules=[MatchedRuleSchema(**r) for r in rule_result["matches"]],
            ml_result=MLResultSchema(**ml_result),
            explanation=ExplanationSchema(**explanation),
            llm_response=llm_content,
            llm_metadata=llm_detail,
            blocked_message=blocked_msg,
            created_at=created_at_iso,
            conversation_id=request.conversation_id,
            turn_index=turn_index,
            session_risk=session_risk,
            ml_skipped=ml_skipped,
            ml_skip_reason=ml_skip_reason,
        )


firewall_service = FirewallService()
