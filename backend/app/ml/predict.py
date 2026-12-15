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
