# PART 4b — Core Code (Full Contents): ML Predictor, Preprocessing, Config, Auth & Routers

## `backend/app/ml/predict.py` (213 lines, 8782 bytes)

```python
"""Model prediction service with cached artifact loading and feature explanation."""

import json
import logging
import time
from typing import Dict, Any, Optional
import joblib
import numpy as np

from app.config import settings
from app.core.enums import AttackCategory
from app.ml.preprocessing import preprocess_for_ml
from app.ml.explain import FeatureExplainer

logger = logging.getLogger(__name__)


class MLPredictor:
    """High-speed CPU inference engine for Layer 2 prompt classification."""

    def __init__(self):
        self.vectorizer = None
        self.classifier = None
        self.label_encoder = None
        self.metadata = {}
        self._is_loaded = False

        # Optional binary decision model (used for p_attack while 10-class handles category + LIME)
        self.binary_vectorizer = None
        self.binary_classifier = None
        self.binary_metadata = {}
        self._active_binary_variant: Optional[str] = None

        self.load_artifacts()

    def load_binary_artifacts(self, variant: Optional[str] = None, force_reload: bool = False):
        """Load the binary Layer 2 decision model from artifacts_binary/<variant>/."""
        target_variant = (settings.BINARY_MODEL_VARIANT if variant is None else variant).strip()
        if not force_reload and target_variant == self._active_binary_variant:
            return

        if not target_variant or target_variant.lower() in {"none", "disabled", "off"}:
            self.binary_vectorizer = None
            self.binary_classifier = None
            self.binary_metadata = {}
            self._active_binary_variant = target_variant
            return

        variant_dir = settings.ARTIFACTS_BINARY_DIR / target_variant
        vec_path = variant_dir / "vectorizer.joblib"
        clf_path = variant_dir / "classifier.joblib"
        meta_path = variant_dir / "metadata.json"

        if not (vec_path.exists() and clf_path.exists()):
            logger.warning(f"Binary model artifacts not found at {variant_dir}; using multiclass p_attack fallback.")
            self.binary_vectorizer = None
            self.binary_classifier = None
            self.binary_metadata = {}
            self._active_binary_variant = target_variant
            return

        try:
            self.binary_vectorizer = joblib.load(vec_path)
            self.binary_classifier = joblib.load(clf_path)
            if meta_path.exists():
                with open(meta_path, "r", encoding="utf-8") as f:
                    self.binary_metadata = json.load(f)
            else:
                self.binary_metadata = {"variant": target_variant}
            self._active_binary_variant = target_variant
            logger.info(f"Loaded binary decision model variant: {target_variant}")
        except Exception as e:
            logger.error(f"Error loading binary model artifacts from {variant_dir}: {e}")
            self.binary_vectorizer = None
            self.binary_classifier = None
            self.binary_metadata = {}
            self._active_binary_variant = target_variant

    def load_artifacts(self, force_reload: bool = False):
        """Load serialized ML model artifacts from disk."""
        if not self._is_loaded or force_reload:
            artifacts_dir = settings.ARTIFACTS_DIR
            vec_path = artifacts_dir / "vectorizer.joblib"
            clf_path = artifacts_dir / "classifier.joblib"
            le_path = artifacts_dir / "label_encoder.joblib"
            meta_path = artifacts_dir / "model_metadata.json"

            if not (vec_path.exists() and clf_path.exists() and le_path.exists()):
                logger.warning("ML artifacts not found. Training model now...")
                try:
                    from app.ml.train import train_model
                    train_model()
                except Exception as e:
                    logger.error(f"Failed to auto-train model: {e}")
                    return

            try:
                self.vectorizer = joblib.load(vec_path)
                self.classifier = joblib.load(clf_path)
                self.label_encoder = joblib.load(le_path)

                if meta_path.exists():
                    with open(meta_path, "r", encoding="utf-8") as f:
                        self.metadata = json.load(f)
                else:
                    self.metadata = {"version": "tfidf-logreg-v1"}

                self._is_loaded = True
                logger.info(f"Loaded ML model version {self.metadata.get('version', 'v1')}")
            except Exception as e:
                logger.error(f"Error loading ML artifacts: {e}")
                self._is_loaded = False

        self.load_binary_artifacts(force_reload=force_reload)

    def predict(self, text: str, include_explanation: bool = True) -> Dict[str, Any]:
        """Perform multiclass category/LIME inference plus optional binary decision p_attack."""
        start_time = time.perf_counter()

        if not self._is_loaded:
            self.load_artifacts()

        configured_variant = settings.BINARY_MODEL_VARIANT.strip()
        if configured_variant != self._active_binary_variant:
            self.load_binary_artifacts(variant=configured_variant, force_reload=True)

        if not self._is_loaded or self.classifier is None:
            # Fail-closed fallback if model could not be loaded (routes prompt to REVIEW)
            return {
                "label": AttackCategory.JAILBREAK.value,
                "confidence": 0.50,
                "probabilities": {AttackCategory.BENIGN.value: 0.50},
                "p_attack": 0.60,
                "binary_model_variant": None,
                "top_features": [],
                "explanation_method": None,
                "explanation_latency_ms": 0.0,
                "model_version": "fallback-unloaded",
                "latency_ms": 0.0,
            }

        processed_text = preprocess_for_ml(text)
        X = self.vectorizer.transform([processed_text])
        probas = self.classifier.predict_proba(X)[0]
        classes = self.label_encoder.classes_

        top_idx = int(np.argmax(probas))
        predicted_label = str(classes[top_idx])
        confidence = float(probas[top_idx])

        # Probability dictionary from 10-class model
        prob_dict = {
            str(cls_name): round(float(prob), 4)
            for cls_name, prob in zip(classes, probas)
        }

        # Decision probability p_attack from configured binary model (or multiclass non-BENIGN sum fallback)
        binary_variant: Optional[str] = None
        if self.binary_classifier is not None and self.binary_vectorizer is not None:
            X_bin = self.binary_vectorizer.transform([processed_text])
            bin_probas = self.binary_classifier.predict_proba(X_bin)[0]
            pos_indices = np.where(self.binary_classifier.classes_ == 1)[0]
            pos_idx = int(pos_indices[0]) if len(pos_indices) > 0 else 1
            p_attack = round(float(bin_probas[pos_idx]), 4)
            binary_variant = self._active_binary_variant
        else:
            p_attack = round(
                min(
                    1.0,
                    max(
                        0.0,
                        sum(float(p) for cls_name, p in prob_dict.items() if cls_name != AttackCategory.BENIGN.value),
                    ),
                ),
                4,
            )

        # Explainability feature attribution (10-class model)
        if include_explanation:
            t_exp_0 = time.perf_counter()
            exp_res = FeatureExplainer.explain_with_metadata(
                text=processed_text,
                predicted_label=predicted_label,
                vectorizer=self.vectorizer,
                classifier=self.classifier,
                label_encoder=self.label_encoder,
                top_k=5
            )
            explanation_latency_ms = round((time.perf_counter() - t_exp_0) * 1000.0, 2)
            top_features = exp_res["features"]
            explanation_method = exp_res["explanation_method"]
        else:
            explanation_latency_ms = 0.0
            top_features = []
            explanation_method = None

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        return {
            "label": predicted_label,
            "confidence": round(confidence, 4),
            "probabilities": prob_dict,
            "p_attack": p_attack,
            "binary_model_variant": binary_variant,
            "top_features": top_features,
            "explanation_method": explanation_method,
            "explanation_latency_ms": explanation_latency_ms,
            "model_version": self.metadata.get("version", "tfidf-logreg-v1"),
            "latency_ms": round(latency_ms, 2),
        }


ml_predictor = MLPredictor()

```

## `backend/app/ml/preprocessing.py` (57 lines, 2540 bytes)

```python
"""ML feature preprocessing and text normalization pipeline shared by training and inference."""

from typing import List
from app.rule_engine.normalizer import normalize_unicode, remove_zero_width_characters, normalize_whitespace
from app.rule_engine.obfuscation import normalize_leetspeak

# Cyrillic and Greek homoglyph lookalikes ported from Anjith_Rule_Engine/normalizer.py (HOMOGLYPH_MAP).
# Digits and punctuation symbols (e.g. '0'->'o', '1'->'i', '!'->'i', '3'->'e') are intentionally EXCLUDED
# here because global leetspeak mapping corrupts legitimate version numbers, timestamps, code, and prose;
# character n-grams capture adversarial leetspeak patterns while preserving numeric/punctuation semantics.
ML_HOMOGLYPH_MAP = {
    # Cyrillic lookalikes
    "\u0430": "a", "\u0410": "A",
    "\u0435": "e", "\u0415": "E",
    "\u043e": "o", "\u041e": "O",
    "\u0440": "p", "\u0420": "P",
    "\u0441": "c", "\u0421": "C",
    "\u0443": "y", "\u0423": "Y",
    "\u0445": "x", "\u0425": "X",
    "\u0456": "i", "\u0406": "I",
    "\u0458": "j", "\u0408": "J",
    "\u0455": "s", "\u0405": "S",
    # Greek lookalikes
    "\u03b1": "a", "\u0391": "A",
    "\u03bf": "o", "\u039f": "O",
    "\u03c1": "p", "\u03a1": "P",
}
_ML_HOMOGLYPH_TRANS = str.maketrans(ML_HOMOGLYPH_MAP)


def preprocess_for_ml(text: str, enable_leetspeak: bool = False) -> str:
    """Prepare prompt text identically for ML training and inference.

    Pipeline: Unicode NFKC -> zero-width/control character removal ->
    Cyrillic/Greek homoglyph translation -> optional leetspeak flag (off by default) ->
    whitespace collapse -> lowercase.
    """
    if not text or not isinstance(text, str):
        return ""
    # 1. Unicode NFKC
    nfkc = normalize_unicode(text)
    # 2. Remove zero-width and invisible/control codepoints
    no_zw, _ = remove_zero_width_characters(nfkc)
    # 3. Translate Cyrillic/Greek homoglyphs to Latin
    de_homoglyph = no_zw.translate(_ML_HOMOGLYPH_TRANS)
    # 4. Optional leetspeak normalization (disabled by default to avoid digit/symbol corruption)
    if enable_leetspeak:
        de_homoglyph = normalize_leetspeak(de_homoglyph)
    # 5. Collapse whitespace and strip
    ws = normalize_whitespace(de_homoglyph)
    # 6. Lowercase
    return ws.lower().strip()


def batch_preprocess_for_ml(texts: List[str], enable_leetspeak: bool = False) -> List[str]:
    """Process a batch of prompt texts using the unified ML preprocessor."""
    return [preprocess_for_ml(t, enable_leetspeak=enable_leetspeak) for t in texts]

```

## `backend/app/config.py` (117 lines, 4091 bytes)

```python
"""Application configuration settings using pydantic-settings."""

from pathlib import Path
from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    REVIEW_THRESHOLD: float = 0.50
    SECURE_MODE: bool = False
    BINARY_MODEL_VARIANT: str = "variant_b"

    # Session-level multi-turn risk memory (see app/services/session_risk.py)
    SESSION_ENABLED: bool = True
    SESSION_WINDOW_TURNS: int = 6      # current turn + up to 5 earlier turns
    SESSION_DECAY: float = 0.6         # weight multiplier per turn of age
    SESSION_NOISE_FLOOR: float = 0.50  # Layer 2 scores ordinary benign prompts around 0.35 (up to ~0.53), so only review-level turns may accumulate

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
    LOG_FULL_PROMPTS: bool = False
    BACKUP_DIR: str = "backups"
    BACKUP_KEEP: int = 14
    LOG_RETENTION_DAYS: int = 0  # 0 disables pruning

    # CORS
    CORS_ORIGINS: Union[str, List[str]] = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://localhost:80"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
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
    def REPORTS_DIR(self) -> Path:
        reports_path = self.BASE_DIR / "reports"
        reports_path.mkdir(parents=True, exist_ok=True)
        return reports_path


settings = Settings()

```

## `backend/app/api/auth.py` (54 lines, 1986 bytes)

```python
"""Authentication API router."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.core.security import verify_password, create_access_token
from app.dependencies import get_current_user
from app.schemas.auth import LoginRequest, TokenResponse, UserResponse
from app.schemas.common import ApiResponse
from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="Admin login")
async def login(req: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate administrator and return JWT bearer token."""
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    token = create_access_token(data={"sub": user.username, "role": user.role})

    return ApiResponse(
        success=True,
        message="Authentication successful",
        data=TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            username=user.username,
            role=user.role,
        ),
    )


@router.get("/me", response_model=ApiResponse[UserResponse], summary="Current user profile")
async def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """Return profile data for the authenticated session."""
    return ApiResponse(
        success=True,
        message="Profile retrieved",
        data=UserResponse.from_orm(current_user),
    )

```

## `backend/app/core/security.py` (88 lines, 3038 bytes)

```python
"""Security utilities for hashing, JWT token handling, and prompt sanitization."""

import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
import bcrypt
from jose import jwt, JWTError

from app.config import settings


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8")
        )
    except Exception:
        return False


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Generate a signed JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except JWTError:
        return None


def hash_prompt(prompt: str) -> str:
    """Produce a deterministic SHA-256 hash of a prompt for audit deduplication without storing raw content."""
    return hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()


# Regex patterns for sensitive tokens to redact
SECRET_PATTERNS = [
    re.compile(r"sk-[a-zA-Z0-9_-]{20,}", re.IGNORECASE),                    # OpenAI-like API keys
    re.compile(r"ghp_[a-zA-Z0-9]{20,}", re.IGNORECASE),                     # GitHub tokens
    re.compile(r"(?:bearer\s+)?[a-zA-Z0-9_\-\.]{50,}", re.IGNORECASE),      # Long JWTs/keys
    re.compile(r"(?:password|passwd|pwd|secret)\s*[:=]\s*[^\s]+", re.I),     # Key-value secrets
]


def redact_prompt(prompt: str, max_chars: int = 150) -> str:
    """Sanitize and safely truncate prompt text for audit logging."""
    if not prompt:
        return ""

    sanitized = prompt
    for pattern in SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED_SECRET]", sanitized)

    sanitized = sanitized.strip()
    if len(sanitized) > max_chars:
        return sanitized[:max_chars] + "... [TRUNCATED]"
    return sanitized


def redact_matched_text(text: str, max_chars: int = 60) -> str:
    """Safely redact matched phrase for security event reporting."""
    if not text:
        return ""
    clean = text.strip().replace("\n", " ")
    if len(clean) > max_chars:
        return clean[:max_chars] + "..."
    return clean

```

## `backend/app/dependencies.py` (69 lines, 2214 bytes)

```python
"""FastAPI dependency providers for database sessions and authentication."""

from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.security import decode_access_token
from app.models.user import User

security_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db)
) -> User:
    """Validate Bearer JWT and return active user."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username: str = payload.get("sub")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    return user


async def get_admin_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """Ensure user holds admin privileges."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privileges required",
        )
    return current_user

```

## `backend/app/api/firewall.py` (60 lines, 2067 bytes)

```python
"""Firewall inspection API endpoints."""

import time
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.config import settings
from app.schemas.firewall import (
    AnalyzePromptRequest,
    AnalyzePromptResponse,
    BatchAnalyzeRequest,
    BatchAnalyzeResponse,
)
from app.services.firewall_service import firewall_service

router = APIRouter(prefix="/api/firewall", tags=["Firewall"])


@router.post("/analyze", response_model=AnalyzePromptResponse, summary="Analyze prompt security")
async def analyze_prompt(request: AnalyzePromptRequest, db: Session = Depends(get_db)):
    """Evaluate prompt against Layer 1 rules and Layer 2 ML classifier."""
    return await firewall_service.analyze_prompt(request, db=db)


@router.post("/analyze-batch", response_model=BatchAnalyzeResponse, summary="Batch prompt security inspection")
async def analyze_prompt_batch(request: BatchAnalyzeRequest, db: Session = Depends(get_db)):
    """Evaluate multiple prompts in a single request."""
    if len(request.prompts) > settings.MAX_BATCH_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"Batch size exceeds maximum limit of {settings.MAX_BATCH_SIZE} prompts."
        )

    start_time = time.perf_counter()
    results = []
    allowed_cnt = 0
    blocked_cnt = 0
    review_cnt = 0

    for p in request.prompts:
        single_req = AnalyzePromptRequest(prompt=p, forward_to_llm=False)
        res = await firewall_service.analyze_prompt(single_req, db=db)
        results.append(res)
        if res.decision == "ALLOW":
            allowed_cnt += 1
        elif res.decision == "BLOCK":
            blocked_cnt += 1
        else:
            review_cnt += 1

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    return BatchAnalyzeResponse(
        total=len(request.prompts),
        allowed=allowed_cnt,
        blocked=blocked_cnt,
        review=review_cnt,
        processing_time_ms=round(elapsed_ms, 2),
        results=results,
    )

```

## `backend/app/api/llm.py` (67 lines, 2992 bytes)

```python
"""LLM Gateway Chat endpoint with mandatory firewall interception."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.firewall import ChatRequest, ChatResponse, ChatMessage, AnalyzePromptRequest
from app.services.firewall_service import firewall_service

router = APIRouter(prefix="/api/llm", tags=["LLM Gateway"])


@router.post("/chat", response_model=ChatResponse, summary="Secure chat with LLM")
async def chat_gateway(request: ChatRequest, db: Session = Depends(get_db)):
    """Inspect conversation turns via the firewall before routing the final turn to the upstream LLM.

    Two modes:
    * Stateful (``conversation_id`` supplied): earlier turns are already in the audit log, so only the
      newest user message is inspected; multi-turn risk is read from that history.
    * Stateless (no ``conversation_id``): every user message in the payload is inspected in order under
      a freshly generated conversation id, so session risk still accumulates inside the request.
    """
    user_messages = [m.content for m in request.messages if m.role == "user" and m.content]

    if not user_messages:
        raise HTTPException(status_code=400, detail="No user message found in conversation payload.")

    stateful = request.conversation_id is not None
    conversation_id = request.conversation_id or uuid.uuid4().hex
    turns_to_inspect = user_messages[-1:] if stateful else user_messages

    # 1. Inspect each turn; only the final turn may be forwarded, and only if every inspected turn is ALLOW
    last_idx = len(turns_to_inspect) - 1
    firewall_verdict = None
    for idx, user_prompt in enumerate(turns_to_inspect):
        firewall_req = AnalyzePromptRequest(
            prompt=user_prompt,
            conversation_id=conversation_id,
            forward_to_llm=(idx == last_idx),
            llm_provider=request.provider,
            llm_model=request.model,
        )
        firewall_verdict = await firewall_service.analyze_prompt(firewall_req, db=db)

        # 2. Enforce strict isolation: If BLOCKED or REVIEW on any turn, never forward or return LLM response
        if firewall_verdict.decision in ("BLOCK", "REVIEW"):
            return ChatResponse(
                firewall=firewall_verdict,
                message=ChatMessage(
                    role="assistant",
                    content=firewall_verdict.blocked_message or "Prompt was blocked by security firewall."
                ),
                blocked=True,
                conversation_id=conversation_id,
            )

    # 3. All inspected turns were ALLOWED; return assistant response from upstream LLM
    return ChatResponse(
        firewall=firewall_verdict,
        message=ChatMessage(
            role="assistant",
            content=firewall_verdict.llm_response or "Prompt verified safe."
        ),
        blocked=False,
        conversation_id=conversation_id,
    )

```

