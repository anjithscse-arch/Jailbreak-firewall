"""Application configuration settings using pydantic-settings."""

from pathlib import Path
from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    """Global firewall system configuration."""

    # Metadata
    APP_NAME: str = "AI Prompt Injection and Jailbreak Detection Firewall"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = "sqlite:///./firewall.db"

    # Security & Auth
    JWT_SECRET_KEY: str = "change-this-super-secret-key-in-production-minimum-32-chars-entropy"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""
    SEED_ON_STARTUP: bool = True

    # Detection & Risk Scoring
    # Default remains variant_b (T=0.70) because v2 did not beat variant_b on validation (Step 9 rule).
    # Set BINARY_MODEL_VARIANT="v2" (with DEFAULT_ML_THRESHOLD=0.60) to select the v2 real-only model.
    DEFAULT_ML_THRESHOLD: float = 0.70
    RULE_BLOCK_THRESHOLD: float = 0.80
    REVIEW_THRESHOLD: float = 0.60
    SECURE_MODE: bool = False
    BINARY_MODEL_VARIANT: str = "variant_b"

    # Binary Layer 2 backend switch ("tfidf" default | "transformer")
    BINARY_MODEL_BACKEND: str = "tfidf"
    TRANSFORMER_MODEL_DIR: str = "app/ml/artifacts_candidates/roberta_real"
    TRANSFORMER_BLOCK_THRESHOLD: float = 0.6607
    TRANSFORMER_REVIEW_THRESHOLD: float = 0.50

    # Session-level multi-turn risk memory (see app/services/session_risk.py)
    SESSION_ENABLED: bool = True
    SESSION_WINDOW_TURNS: int = 6      # current turn + up to 5 earlier turns
    SESSION_DECAY: float = 0.6         # weight multiplier per turn of age
    SESSION_NOISE_FLOOR: float = 0.60  # matches REVIEW_THRESHOLD so ordinary greetings (~0.54-0.55) neither trigger review nor accumulate

    # LLM Gateway
    LLM_PROVIDER: str = "mock"  # mock | ollama | openai | rest
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    REST_LLM_URL: str = ""
    REST_LLM_METHOD: str = "POST"
    LLM_TIMEOUT_SECONDS: float = 15.0

    # Constraints & Audit Controls
    MAX_PROMPT_LENGTH: int = 10000
    MAX_BATCH_SIZE: int = 50
    MAX_CHAT_MESSAGES: int = 50
    MAX_UPLOAD_BYTES: int = 25 * 1024 * 1024  # 25 MB
    REGEX_CACHE_SIZE: int = 256
    REGEX_TIMEOUT_SECONDS: float = 0.2
    LOG_FULL_PROMPTS: bool = False
    BACKUP_DIR: str = "backups"
    BACKUP_KEEP: int = 14
    LOG_RETENTION_DAYS: int = 0  # 0 disables pruning

    # In-memory sliding-window rate limits (single-process only)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_LOGIN_MAX: int = 10
    RATE_LIMIT_ANALYZE_MAX: int = 120
    RATE_LIMIT_BATCH_MAX: int = 30
    RATE_LIMIT_CHAT_MAX: int = 120

    # CORS
    CORS_ORIGINS: Union[str, List[str]] = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://localhost:80"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in {"production", "prod"}

    @property
    def BASE_DIR(self) -> Path:
        return Path(__file__).resolve().parent.parent

    @property
    def APP_DIR(self) -> Path:
        return Path(__file__).resolve().parent

    @property
    def DATA_DIR(self) -> Path:
        data_path = self.BASE_DIR / "data"
        data_path.mkdir(parents=True, exist_ok=True)
        return data_path

    @property
    def ARTIFACTS_DIR(self) -> Path:
        artifacts_path = self.APP_DIR / "ml" / "artifacts"
        artifacts_path.mkdir(parents=True, exist_ok=True)
        return artifacts_path

    @property
    def ARTIFACTS_BINARY_DIR(self) -> Path:
        binary_path = self.APP_DIR / "ml" / "artifacts_binary"
        binary_path.mkdir(parents=True, exist_ok=True)
        return binary_path

    @property
    def RESOLVED_TRANSFORMER_MODEL_DIR(self) -> Path:
        model_path = Path(self.TRANSFORMER_MODEL_DIR)
        return model_path if model_path.is_absolute() else (self.BASE_DIR / model_path)

    @property
    def REPORTS_DIR(self) -> Path:
        reports_path = self.BASE_DIR / "reports"
        reports_path.mkdir(parents=True, exist_ok=True)
        return reports_path


settings = Settings()
