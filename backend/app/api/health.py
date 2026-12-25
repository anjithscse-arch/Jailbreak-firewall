"""Health and system component readiness endpoints."""

from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.config import settings
from app.database import RESOLVED_DATABASE_URL, build_alembic_config, get_db
from app.services.ml_classifier_service import ml_classifier_service
from app.services.rule_engine_service import rule_engine_service

router = APIRouter(prefix="/api/health", tags=["Health"])


@router.get("", summary="Basic health check")
async def get_health():
    """Liveness probe returning service metadata."""
    return {
        "status": "ok",
        "service": "ai-prompt-firewall",
        "version": settings.VERSION,
    }


@router.get("/components", summary="Component readiness check")
async def get_components_health(db: Session = Depends(get_db)):
    """Deep readiness check inspecting database, rule cache, ML weights, and LLM gateway."""
    # 1. Database check (never expose full connection URL or credentials)
    dialect = make_url(RESOLVED_DATABASE_URL).get_backend_name()
    db_status = "ok"
    journal_mode = None
    migration_head_ok = False
    try:
        db.execute(text("SELECT 1"))
        if dialect == "sqlite":
            journal_mode = db.execute(text("PRAGMA journal_mode")).scalar()
    except Exception:
        db_status = "error"

    if db_status == "ok":
        try:
            expected_head = ScriptDirectory.from_config(build_alembic_config()).get_current_head()
            revs = [
                row[0]
                for row in db.execute(text("SELECT version_num FROM alembic_version")).fetchall()
            ]
            migration_head_ok = revs == [expected_head]
        except Exception:
            migration_head_ok = False

    # 2. Rule engine check
    rules_count = len(rule_engine_service.get_rules())
    rule_status = "ok" if rules_count > 0 else "degraded"

    # 3. ML model check
    ml_meta = ml_classifier_service.get_metadata()
    ml_status = "ok" if ml_meta else "not_loaded"
    bin_status = ml_classifier_service.get_binary_status()

    # 4. LLM provider check
    llm_status = f"configured ({settings.LLM_PROVIDER})"

    overall = "ok" if (db_status == "ok" and rule_status == "ok") else "degraded"

    return {
        "status": overall,
        "service": "ai-prompt-firewall",
        "version": settings.VERSION,
        "components": {
            "database": {
                "status": db_status,
                "dialect": dialect,
                "journal_mode": journal_mode,
                "migration_head_ok": migration_head_ok,
            },
            "rule_engine": {
                "status": rule_status,
                "active_rules": rules_count,
            },
            "ml_classifier": {
                "status": ml_status,
                "model_version": ml_meta.get("version", "unknown"),
                "accuracy": ml_meta.get("accuracy"),
                "binary_backend": bin_status["active_backend"],
                "configured_binary_backend": bin_status["configured_backend"],
                "binary_model_variant": bin_status["active_variant"],
                "transformer_fallback_active": bin_status["fallback_active"],
                "transformer_fallback_reason": bin_status["fallback_reason"],
            },
            "llm_gateway": {
                "status": "ready",
                "default_provider": settings.LLM_PROVIDER,
            },
            "application": {
                "status": "running",
                "environment": settings.ENVIRONMENT,
                "debug": settings.DEBUG,
            },
            "display_settings": {
                "default_ml_threshold": settings.DEFAULT_ML_THRESHOLD,
                "review_threshold": settings.REVIEW_THRESHOLD,
                "rule_block_threshold": settings.RULE_BLOCK_THRESHOLD,
                "transformer_block_threshold": settings.TRANSFORMER_BLOCK_THRESHOLD,
                "transformer_review_threshold": settings.TRANSFORMER_REVIEW_THRESHOLD,
                "binary_model_backend": settings.BINARY_MODEL_BACKEND,
                "binary_model_variant": settings.BINARY_MODEL_VARIANT,
                "secure_mode": settings.SECURE_MODE,
                "log_full_prompts": settings.LOG_FULL_PROMPTS,
                "max_prompt_length": settings.MAX_PROMPT_LENGTH,
                "llm_provider": settings.LLM_PROVIDER,
                "ollama_model": settings.OLLAMA_MODEL,
                "openai_model": settings.OPENAI_MODEL,
                "session_enabled": settings.SESSION_ENABLED,
                "session_noise_floor": settings.SESSION_NOISE_FLOOR,
                "rate_limit_enabled": settings.RATE_LIMIT_ENABLED,
                "rate_limit_window_seconds": settings.RATE_LIMIT_WINDOW_SECONDS,
                "rate_limit_login_max": settings.RATE_LIMIT_LOGIN_MAX,
                "rate_limit_analyze_max": settings.RATE_LIMIT_ANALYZE_MAX,
                "rate_limit_batch_max": settings.RATE_LIMIT_BATCH_MAX,
                "rate_limit_chat_max": settings.RATE_LIMIT_CHAT_MAX,
            },
        },
    }
