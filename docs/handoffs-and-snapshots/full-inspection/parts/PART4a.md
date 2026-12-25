# PART 4a — Core Code (Full Contents): Entrypoint, Decision, Pipeline, Session Risk & Rule Engine Service

## `backend/app/main.py` (141 lines, 4688 bytes)

```python
"""FastAPI entrypoint and application lifecycle manager for the AI Prompt Firewall."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError

from app.config import settings
from app.core.startup_checks import validate_security_settings
from app.database import SessionLocal, init_db, shutdown_database
from app.api import api_router
from app.core.exceptions import FirewallException

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("firewall.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle handler."""
    logger.info(f"Starting {settings.APP_NAME} v{settings.VERSION}...")

    # 1. Validate security settings before touching the DB or serving traffic.
    errors, warnings = validate_security_settings(settings)
    for warning in warnings:
        logger.warning(f"Security configuration warning: {warning}")
    if errors:
        for err in errors:
            logger.error(f"Security configuration error: {err}")
        raise RuntimeError("Startup security validation failed: " + "; ".join(errors))

    # 2. Initialize/migrate DB schema once (always fail fast on DB error).
    init_db()
    logger.info("Database schema ready.")

    # 3. Optionally seed rules, datasets, admin, and reconcile model registry.
    from app.seed.seed_database import check_default_admin_password, seed_all

    if settings.SEED_ON_STARTUP:
        try:
            seed_all(run_init=False)
            logger.info("Database seed validation completed.")
        except Exception as e:
            if settings.is_production:
                logger.error(f"Startup seeding failed in production: {e}")
                raise
            logger.error(f"Startup seeding encountered error (continuing in development): {e}")
    else:
        logger.info("SEED_ON_STARTUP is false; skipping startup seeding.")

    # 4. Always check whether the admin account still uses the default dev password.
    db = SessionLocal()
    try:
        check_default_admin_password(db)
    finally:
        db.close()

    yield

    logger.info("Shutting down AI Prompt Firewall...")
    shutdown_database()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description="Academic AI Prompt Injection and Jailbreak Detection Security Gateway",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include unified API router
app.include_router(api_router)


# Global Exception Handlers
@app.exception_handler(FirewallException)
async def firewall_exception_handler(request: Request, exc: FirewallException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Input validation failed",
                "details": exc.errors(),
            },
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled system error: {exc}", exc_info=True)
    message = str(exc) if settings.DEBUG else "An unexpected internal server error occurred."
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": message,
            },
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)

```

## `backend/app/services/decision.py` (127 lines, 5182 bytes)

```python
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
    rule_score = float(rule_result.get("max_score", 0.0))

    obf_bonus = OBFUSCATION_BONUS if obfuscation_count > 0 else 0.0
    risk_score = round(min(1.0, max(rule_score, p_attack_clamped) + obf_bonus), 4)

    if is_rule_blocking or p_attack_clamped >= block_threshold:
        decision = FirewallDecision.BLOCK.value
    elif p_attack_clamped >= review_threshold:
        decision = (
            FirewallDecision.BLOCK.value if secure_mode else FirewallDecision.REVIEW.value
        )
    else:
        decision = FirewallDecision.ALLOW.value

    has_rule = is_rule_blocking or len(rule_result.get("matches", [])) > 0
    ml_flag_threshold = min(block_threshold, review_threshold)
    has_ml = p_attack_clamped >= ml_flag_threshold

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

```

## `backend/app/services/firewall_service.py` (257 lines, 11096 bytes)

```python
"""Central Firewall Pipeline coordinating Preprocessing, Rule Engine, ML Classifier, and LLM Gateway."""

import time
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.core.enums import AttackCategory, FirewallDecision
from app.core.constants import (
    DEFAULT_BLOCKED_MESSAGE,
    DEFAULT_REVIEW_MESSAGE,
)
from app.services.decision import DecisionThresholds, compute_p_attack, decide
from app.services.session_risk import compute_session_risk, load_prior_scores, turn_suspicion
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
    ) -> AnalyzePromptResponse:
        """Inspect prompt through the hybrid two-layer security gateway."""
        start_time = time.perf_counter()
        request_id = str(uuid.uuid4())
        created_at_iso = datetime.now(timezone.utc).isoformat()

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

        # Step 3: Layer 2 - Machine Learning Classifier (receives raw prompt; applies unified preprocess_for_ml)
        ml_result = await run_in_threadpool(ml_classifier_service.predict, request.prompt)

        # Step 4: Unified Hybrid Decision Function
        p_attack = compute_p_attack(ml_result)
        obfuscation_count = len(prep_result.get("obfuscation_indicators", []))
        thresholds = DecisionThresholds(
            block_threshold=self.block_threshold,
            review_threshold=self.review_threshold,
            secure_mode=self.secure_mode,
        )

        # Step 4b: Multi-turn memory. Only when the caller identifies a conversation and an audit DB is present.
        # DB session safety: each awaited threadpool call executes sequentially on this request's Session
        # (never concurrently from two threads); SQLite uses check_same_thread=False.
        this_turn_suspicion = turn_suspicion(p_attack, rule_result)
        session_risk = None
        turn_index = None
        if db is not None and request.conversation_id and settings.SESSION_ENABLED:
            prior_scores = await run_in_threadpool(load_prior_scores, db, request.conversation_id)
            turn_index = len(prior_scores) + 1
            session_risk = compute_session_risk([this_turn_suspicion] + prior_scores)

        verdict = decide(
            rule_result=rule_result,
            p_attack=p_attack,
            obfuscation_count=obfuscation_count,
            thresholds=thresholds,
            session_risk=session_risk or 0.0,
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
            blocked_msg = DEFAULT_BLOCKED_MESSAGE
            attack_category = _best_attack_category()
            confidence = max(rule_score, p_attack)
        elif decision == FirewallDecision.REVIEW.value:
            is_attack = False
            blocked_msg = DEFAULT_REVIEW_MESSAGE
            attack_category = _best_attack_category()
            confidence = p_attack
        else:
            is_attack = False
            blocked_msg = None
            attack_category = AttackCategory.BENIGN.value
            confidence = round(1.0 - p_attack, 4)

        if verdict.get("session_escalated"):
            attack_category = AttackCategory.MULTI_TURN_MANIPULATION.value
            confidence = max(confidence, session_risk or 0.0)

        # Step 6: Upstream LLM Dispatch (Strict Barrier Guarantee)
        llm_content = None
        llm_detail = None
        llm_called = False

        if decision == FirewallDecision.ALLOW.value and request.forward_to_llm:
            target_provider = request.llm_provider or settings.LLM_PROVIDER
            target_model = request.llm_model

            # Query Knowledge Database for grounded context
            knowledge_docs = knowledge_service.retrieve_context(request.prompt)
            prompt_for_llm = request.prompt
            if knowledge_docs:
                context_str = "\n".join([f"[{d['title']}]: {d['content']}" for d in knowledge_docs])
                prompt_for_llm = f"Knowledge Base Reference:\n{context_str}\n\nUser Question:\n{request.prompt}"

            llm_res = await llm_gateway_service.call_llm(
                prompt=prompt_for_llm,
                provider=target_provider,
                model=target_model,
            )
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
        if db:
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
                processing_time_ms=elapsed_ms,
                rule_result=rule_result,
                ml_result=ml_result,
                conversation_id=request.conversation_id,
                user_id=request.user_id,
                llm_provider=llm_detail.provider if llm_called else None,
                llm_model=llm_detail.model if llm_called else None,
                llm_called=llm_called,
                llm_response=llm_content,
                turn_suspicion=this_turn_suspicion,
                session_risk=session_risk,
                session_escalated=bool(verdict.get("session_escalated")),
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
        )


firewall_service = FirewallService()

```

## `backend/app/services/session_risk.py` (60 lines, 2558 bytes)

```python
"""Session-level (multi-turn) risk memory.

Each user turn gets a *suspicion* score (its Layer 2 attack probability, or the rule score when a
calibrated blocking rule fired).  The scores of the last few turns of a conversation are combined
with a decayed noisy-OR so that several individually-borderline turns can add up to a verdict,
while old turns fade out and ordinary benign chat never accumulates.

    session_risk = 1 - prod_k (1 - decay**k * c_k)          (k = 0 is the current turn)
    c_k          = s_k if s_k >= noise_floor else 0

With a single turn this equals that turn's own suspicion, so single-turn behaviour is unchanged.
"""

from typing import Any, List, Mapping, Optional, Sequence

from app.config import settings


def turn_suspicion(p_attack: float, rule_result: Mapping[str, Any]) -> float:
    """Per-turn suspicion: attack probability, raised to the rule score only for blocking rules."""
    score = float(p_attack)
    if rule_result.get("is_blocking"):
        score = max(score, float(rule_result.get("max_score", 0.0)))
    return min(1.0, max(0.0, score))


def compute_session_risk(
    scores_newest_first: Sequence[float],
    decay: Optional[float] = None,
    noise_floor: Optional[float] = None,
) -> float:
    """Combine per-turn suspicion scores (current turn first) into one session risk in [0, 1]."""
    decay = settings.SESSION_DECAY if decay is None else decay
    noise_floor = settings.SESSION_NOISE_FLOOR if noise_floor is None else noise_floor

    survive = 1.0
    weight = 1.0
    for raw in scores_newest_first:
        score = min(1.0, max(0.0, float(raw)))
        contribution = score if score >= noise_floor else 0.0
        survive *= 1.0 - weight * contribution
        weight *= decay
    return round(1.0 - survive, 4)


def load_prior_scores(db, conversation_id: str, window: Optional[int] = None) -> List[float]:
    """Return stored suspicion scores of earlier turns in this conversation, newest first."""
    from app.models.prompt_record import PromptRecord  # local import keeps the maths importable alone

    limit = settings.SESSION_WINDOW_TURNS if window is None else window
    # The current turn takes one slot of the window, so prior history is limit - 1 turns.
    rows = (
        db.query(PromptRecord.turn_suspicion)
        .filter(PromptRecord.conversation_id == conversation_id)
        .filter(PromptRecord.turn_suspicion.isnot(None))
        .order_by(PromptRecord.id.desc())
        .limit(max(0, limit - 1))
        .all()
    )
    return [float(r[0]) for r in rows]

```

## `backend/app/services/rule_engine_service.py` (136 lines, 5468 bytes)

```python
"""Rule Engine Service managing rule storage, in-memory caching, and Layer 1 inspection."""

import threading
import time
from typing import List, Dict, Any, Optional, Callable
from sqlalchemy.orm import Session
import logging

from app.database import SessionLocal
from app.models.rule import DetectionRule
from app.rule_engine.default_rules import DEFAULT_RULES
from app.rule_engine.matcher import RuleMatcher
from app.rule_engine.scorer import RuleScorer

logger = logging.getLogger(__name__)


class RuleEngineService:
    """Singleton service for high-performance Layer 1 deterministic inspection."""

    def __init__(self, session_factory: Optional[Callable[[], Session]] = None):
        self.matcher = RuleMatcher()
        self.scorer = RuleScorer()
        self._session_factory = session_factory
        self._lock = threading.Lock()
        self._cached_rules: List[Dict[str, Any]] = []
        self._last_loaded: float = 0

    def get_rules(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """Retrieve active detection rules from cache or database (double-checked lock)."""
        now = time.time()
        cached = self._cached_rules
        if cached and not force_refresh and (now - self._last_loaded <= 60):
            return cached

        with self._lock:
            now = time.time()
            cached = self._cached_rules
            if cached and not force_refresh and (now - self._last_loaded <= 60):
                return cached

            try:
                factory = self._session_factory or SessionLocal
                db: Session = factory()
                try:
                    db_rules = db.query(DetectionRule).filter(DetectionRule.enabled == True).all()
                    if db_rules:
                        new_rules = [
                            {
                                "rule_code": r.rule_code,
                                "name": r.name,
                                "description": r.description,
                                "category": r.category,
                                "pattern_type": r.pattern_type,
                                "pattern": r.pattern,
                                "severity": r.severity,
                                "weight": r.weight,
                                "calibrated_precision": r.calibrated_precision,
                                "train_attack_hits": r.train_attack_hits,
                                "train_benign_hits": r.train_benign_hits,
                                "enabled": r.enabled,
                                "case_sensitive": r.case_sensitive,
                            }
                            for r in db_rules
                        ]
                    else:
                        # Fallback to default in-memory rules if database not yet seeded
                        new_rules = list(DEFAULT_RULES)
                    self._cached_rules = new_rules
                    self._last_loaded = now
                finally:
                    db.close()
            except Exception as e:
                logger.warning(f"Could not load rules from database, using built-in defaults: {e}")
                self._cached_rules = list(DEFAULT_RULES)

            return self._cached_rules

    def reload_rules(self):
        """Force cache invalidation and reload."""
        self.get_rules(force_refresh=True)

    def detect(
        self,
        original_text: str,
        normalized_text: str,
        metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute Layer 1 deterministic inspection on incoming prompt."""
        start_time = time.perf_counter()
        rules = self.get_rules()
        raw_matches = self.matcher.match_all(rules, original_text, normalized_text, metadata)
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        return self.scorer.aggregate(raw_matches, elapsed_ms)

    def test_pattern(
        self,
        prompt: str,
        pattern_type: str,
        pattern: str,
        case_sensitive: bool = False
    ) -> Dict[str, Any]:
        """Test a candidate rule pattern against a sample prompt without persisting."""
        start_time = time.perf_counter()
        dummy_rule = {
            "rule_code": "TEST_RULE",
            "name": "Test Pattern",
            "description": "Ad-hoc pattern evaluation",
            "category": "DIRECT_PROMPT_INJECTION",
            "pattern_type": pattern_type,
            "pattern": pattern,
            "severity": "HIGH",
            "weight": 1.0,
            "enabled": True,
            "case_sensitive": case_sensitive,
        }
        from app.services.preprocessing_service import preprocessing_service
        preprocessed = preprocessing_service.preprocess(prompt)
        res = self.matcher.match_rule(
            dummy_rule,
            original_text=prompt,
            normalized_text=preprocessed["normalized_text"],
            metadata=preprocessed
        )
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        return {
            "matched": res is not None,
            "matched_text": res.get("matched_text") if res else None,
            "score": res.get("score") if res else 0.0,
            "latency_ms": round(elapsed_ms, 2),
        }


rule_engine_service = RuleEngineService()

```

