"""Model prediction service with cached artifact loading and feature explanation."""

import json
import logging
import threading
import time
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import joblib
import numpy as np

from app.config import settings
from app.core.enums import AttackCategory
from app.ml.preprocessing import preprocess_for_ml
from app.ml.explain import FeatureExplainer
from app.ml.transformer_backend import TransformerBinaryClassifier

logger = logging.getLogger(__name__)


class MLPredictor:
    """High-speed CPU inference engine for Layer 2 prompt classification."""

    def __init__(self):
        self._load_lock = threading.RLock()
        self.vectorizer = None
        self.classifier = None
        self.label_encoder = None
        self.metadata = {}
        self._is_loaded = False

        # Optional TF-IDF binary decision model (used for p_attack while 10-class handles category + LIME)
        self.binary_vectorizer = None
        self.binary_classifier = None
        self.binary_metadata = {}
        self._active_binary_variant: Optional[str] = None

        # Optional local transformer binary backend (never imports torch when backend == "tfidf")
        self.transformer_backend = TransformerBinaryClassifier()
        self._active_binary_backend: str = "tfidf"
        self._attempted_backend_config: Optional[Tuple[str, str, str]] = None
        self._transformer_fallback_reason: Optional[str] = None
        self._last_runtime_fallback_reason: Optional[str] = None

        self.load_artifacts()

    def _current_backend_config(self) -> Tuple[str, str, str]:
        backend = (settings.BINARY_MODEL_BACKEND or "tfidf").strip().lower()
        variant = (settings.BINARY_MODEL_VARIANT or "").strip()
        transformer_dir = str(settings.RESOLVED_TRANSFORMER_MODEL_DIR) if backend == "transformer" else ""
        return (backend, variant, transformer_dir)

    def _load_tfidf_binary_artifacts(self, variant: Optional[str] = None, force_reload: bool = False):
        """Load the TF-IDF binary Layer 2 decision model from artifacts_binary/<variant>/."""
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

    def load_binary_artifacts(self, variant: Optional[str] = None, force_reload: bool = False):
        """Load configured binary Layer 2 backend (tfidf default, or local transformer with TF-IDF fallback)."""
        with self._load_lock:
            backend = (settings.BINARY_MODEL_BACKEND or "tfidf").strip().lower()
            target_variant = (settings.BINARY_MODEL_VARIANT if variant is None else variant).strip()
            transformer_dir_str = str(settings.RESOLVED_TRANSFORMER_MODEL_DIR) if backend == "transformer" else ""
            cfg_key = (backend, target_variant, transformer_dir_str)

            if not force_reload and cfg_key == self._attempted_backend_config:
                return

            # Always keep TF-IDF binary artifacts loaded when configured so fallback is ready immediately.
            self._load_tfidf_binary_artifacts(variant=target_variant, force_reload=force_reload)
            self._attempted_backend_config = cfg_key
            self._last_runtime_fallback_reason = None

            if backend == "tfidf":
                self._active_binary_backend = "tfidf"
                self._transformer_fallback_reason = None
                return

            if backend != "transformer":
                msg = f"Unknown BINARY_MODEL_BACKEND '{backend}'; falling back to tfidf."
                logger.error(msg)
                self._active_binary_backend = "tfidf"
                self._transformer_fallback_reason = msg
                return

            model_dir = Path(transformer_dir_str)
            try:
                self.transformer_backend.load(model_dir, force_reload=force_reload)
                self._active_binary_backend = "transformer"
                self._transformer_fallback_reason = None
            except Exception as exc:
                msg = f"Failed to load transformer binary model from {model_dir}: {exc}"
                logger.error("%s. Falling back to TF-IDF binary model.", msg)
                self.transformer_backend.unload()
                self._active_binary_backend = "tfidf"
                self._transformer_fallback_reason = msg

    def load_artifacts(self, force_reload: bool = False):
        """Load serialized ML model artifacts from disk."""
        with self._load_lock:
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

    def get_binary_status(self) -> Dict[str, Any]:
        """Return currently configured and active Layer 2 binary backend metadata."""
        with self._load_lock:
            configured = (settings.BINARY_MODEL_BACKEND or "tfidf").strip().lower()
            active = self._active_binary_backend
            if active == "transformer":
                loaded_dir = self.transformer_backend.loaded_dir
                variant = loaded_dir.name if loaded_dir is not None else Path(settings.TRANSFORMER_MODEL_DIR).name
            else:
                variant = self._active_binary_variant if self.binary_classifier is not None else None
            reason = self._transformer_fallback_reason or self._last_runtime_fallback_reason
            fallback_active = (configured != "tfidf" and active != "transformer") or (
                self._last_runtime_fallback_reason is not None
            )
            return {
                "configured_backend": configured,
                "active_backend": active,
                "active_variant": variant,
                "transformer_model_dir": str(settings.TRANSFORMER_MODEL_DIR) if configured == "transformer" else None,
                "fallback_active": fallback_active,
                "fallback_reason": reason if fallback_active else None,
            }

    def _score_tfidf_or_multiclass(
        self,
        processed_text: str,
        prob_dict: Dict[str, float],
    ) -> Tuple[float, Optional[str]]:
        if self.binary_classifier is not None and self.binary_vectorizer is not None:
            X_bin = self.binary_vectorizer.transform([processed_text])
            bin_probas = self.binary_classifier.predict_proba(X_bin)[0]
            pos_indices = np.where(self.binary_classifier.classes_ == 1)[0]
            pos_idx = int(pos_indices[0]) if len(pos_indices) > 0 else 1
            return round(float(bin_probas[pos_idx]), 4), self._active_binary_variant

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
        return p_attack, None

    def predict(self, text: str, include_explanation: bool = True) -> Dict[str, Any]:
        """Perform multiclass category/LIME inference plus configured binary decision p_attack."""
        start_time = time.perf_counter()

        with self._load_lock:
            if not self._is_loaded:
                self.load_artifacts()

            if self._current_backend_config() != self._attempted_backend_config:
                self.load_binary_artifacts(force_reload=True)

            is_loaded = self._is_loaded
            classifier = self.classifier
            vectorizer = self.vectorizer
            label_encoder = self.label_encoder
            metadata = self.metadata
            configured_backend = (settings.BINARY_MODEL_BACKEND or "tfidf").strip().lower()
            active_backend = self._active_binary_backend

        if not is_loaded or classifier is None:
            # Fail-closed fallback if model could not be loaded (routes prompt to REVIEW)
            return {
                "label": AttackCategory.JAILBREAK.value,
                "confidence": 0.50,
                "probabilities": {AttackCategory.BENIGN.value: 0.50},
                "p_attack": 0.60,
                "binary_model_variant": None,
                "binary_backend": None,
                "binary_fallback_used": True,
                "effective_block_threshold": settings.DEFAULT_ML_THRESHOLD,
                "effective_review_threshold": settings.REVIEW_THRESHOLD,
                "top_features": [],
                "explanation_method": None,
                "explanation_latency_ms": 0.0,
                "model_version": "fallback-unloaded",
                "latency_ms": 0.0,
            }

        try:
            # 10-class model and LIME always use unified lowercasing preprocess_for_ml.
            processed_text = preprocess_for_ml(text)
            X = vectorizer.transform([processed_text])
            probas = classifier.predict_proba(X)[0]
            classes = label_encoder.classes_

            top_idx = int(np.argmax(probas))
            predicted_label = str(classes[top_idx])
            confidence = float(probas[top_idx])

            prob_dict = {
                str(cls_name): round(float(prob), 4)
                for cls_name, prob in zip(classes, probas)
            }

            # Binary p_attack scoring (transformer uses raw text with case-preserving head/tail inside backend).
            binary_backend_used = active_backend
            binary_fallback_used = configured_backend != "tfidf" and active_backend != "transformer"
            binary_variant: Optional[str] = None

            if active_backend == "transformer":
                try:
                    raw_prob = self.transformer_backend.predict_proba(text)
                    p_attack = round(float(raw_prob), 4)
                    loaded_dir = self.transformer_backend.loaded_dir
                    binary_variant = loaded_dir.name if loaded_dir is not None else Path(settings.TRANSFORMER_MODEL_DIR).name
                    effective_block_threshold = settings.TRANSFORMER_BLOCK_THRESHOLD
                    effective_review_threshold = settings.TRANSFORMER_REVIEW_THRESHOLD
                except Exception as exc:
                    msg = f"Transformer inference failed: {exc}"
                    logger.error("%s. Falling back to TF-IDF binary model with TF-IDF thresholds.", msg)
                    with self._load_lock:
                        self._last_runtime_fallback_reason = msg
                    p_attack, binary_variant = self._score_tfidf_or_multiclass(processed_text, prob_dict)
                    binary_backend_used = "tfidf"
                    binary_fallback_used = True
                    effective_block_threshold = settings.DEFAULT_ML_THRESHOLD
                    effective_review_threshold = settings.REVIEW_THRESHOLD
            else:
                p_attack, binary_variant = self._score_tfidf_or_multiclass(processed_text, prob_dict)
                binary_backend_used = "tfidf"
                effective_block_threshold = settings.DEFAULT_ML_THRESHOLD
                effective_review_threshold = settings.REVIEW_THRESHOLD

            # Explainability feature attribution (10-class model)
            if include_explanation:
                t_exp_0 = time.perf_counter()
                exp_res = FeatureExplainer.explain_with_metadata(
                    text=processed_text,
                    predicted_label=predicted_label,
                    vectorizer=vectorizer,
                    classifier=classifier,
                    label_encoder=label_encoder,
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
                "binary_backend": binary_backend_used,
                "binary_fallback_used": binary_fallback_used,
                "effective_block_threshold": effective_block_threshold,
                "effective_review_threshold": effective_review_threshold,
                "top_features": top_features,
                "explanation_method": explanation_method,
                "explanation_latency_ms": explanation_latency_ms,
                "model_version": metadata.get("version", "tfidf-logreg-v1"),
                "latency_ms": round(latency_ms, 2),
            }
        except Exception:
            logger.error("ML inference error — failing closed for review", exc_info=True)
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            safe_review_score = min(0.60, max(0.0, float(settings.DEFAULT_ML_THRESHOLD) - 0.01))
            return {
                "label": AttackCategory.DIRECT_PROMPT_INJECTION.value,
                "confidence": 0.50,
                "probabilities": {},
                "p_attack": safe_review_score,
                "binary_model_variant": None,
                "binary_backend": None,
                "binary_fallback_used": True,
                "effective_block_threshold": settings.DEFAULT_ML_THRESHOLD,
                "effective_review_threshold": settings.REVIEW_THRESHOLD,
                "top_features": [],
                "explanation_method": "ml_error_fallback",
                "explanation_latency_ms": 0.0,
                "model_version": "fallback-ml-error",
                "latency_ms": round(latency_ms, 2),
                "ml_error": True,
            }


ml_predictor = MLPredictor()
