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
    sanitized_errors = [
        {
            "type": err.get("type"),
            "loc": err.get("loc"),
            "msg": err.get("msg"),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Input validation failed",
                "details": sanitized_errors,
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
