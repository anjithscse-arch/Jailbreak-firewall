# Transformer Integration & Scoring Info — Part 2 of 5 (Part A: Files 4–6, Part B Q1 & Q3, Part C)

## `backend/app/services/ml_classifier_service.py` (24 lines, 869 bytes)

```python
"""ML Classifier Service providing Layer 2 inspection and model lifecycle management."""

from typing import Dict, Any
from app.ml.predict import ml_predictor


class MLClassifierService:
    """Service wrapper for ML inference and explainability."""

    def predict(self, text: str, include_explanation: bool = True) -> Dict[str, Any]:
        """Classify prompt text using the active ML models."""
        return ml_predictor.predict(text, include_explanation=include_explanation)

    def reload(self):
        """Reload serialized model weights."""
        ml_predictor.load_artifacts(force_reload=True)
        ml_predictor.load_binary_artifacts(force_reload=True)

    def get_metadata(self) -> Dict[str, Any]:
        """Return active model version and evaluation metrics."""
        return ml_predictor.metadata


ml_classifier_service = MLClassifierService()

```

## `backend/app/services/explanation_service.py` (107 lines, 4551 bytes)

```python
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

```

## `backend/app/ml/explain.py` (173 lines, 6564 bytes)

```python
"""Explainability module utilizing LIME (Local Interpretable Model-Agnostic Explanations).

Implements Section IV.F and Figure 9 of the base paper:
'JailbreakTracer: Explainable Detection of Jailbreaking Prompts in LLMs Using Synthetic Data Generation'
(IEEE Access, 2025).
"""

import logging
from typing import List, Dict, Any, Callable
import numpy as np
from lime.lime_text import LimeTextExplainer
from app.core.enums import AttackCategory

logger = logging.getLogger(__name__)


class FeatureExplainer:
    """Computes transparent, token-level feature attribution using LIME."""

    _explainer: LimeTextExplainer = None

    @classmethod
    def get_lime_explainer(cls, class_names: List[str]) -> LimeTextExplainer:
        if cls._explainer is None:
            cls._explainer = LimeTextExplainer(
                class_names=class_names,
                random_state=42
            )
        return cls._explainer

    @classmethod
    def explain_with_metadata(
        cls,
        text: str,
        predicted_label: str,
        vectorizer: Any,
        classifier: Any,
        label_encoder: Any,
        top_k: int = 6,
        num_samples: int = 100
    ) -> Dict[str, Any]:
        """Run LIME text perturbation and return features, explanation_method, and error info."""
        if not hasattr(classifier, "predict_proba"):
            logger.warning("Classifier lacks predict_proba; falling back to tfidf_fallback.")
            feats = cls._fallback_tfidf_explain(text, predicted_label, vectorizer, classifier, label_encoder, top_k)
            return {"features": feats, "explanation_method": "tfidf_fallback", "error": "Classifier has no predict_proba"}

        classes = list(label_encoder.classes_)
        if predicted_label not in classes:
            msg = f"Predicted label {predicted_label!r} not in label_encoder classes."
            logger.warning(f"LIME explanation skipped, using tfidf_fallback: {msg}")
            feats = cls._fallback_tfidf_explain(text, predicted_label, vectorizer, classifier, label_encoder, top_k)
            return {"features": feats, "explanation_method": "tfidf_fallback", "error": msg}

        target_class_idx = classes.index(predicted_label)

        def predict_proba_fn(texts: List[str]) -> np.ndarray:
            X = vectorizer.transform(texts)
            return classifier.predict_proba(X)

        try:
            explainer = cls.get_lime_explainer(classes)
            # LIME local perturbation
            exp = explainer.explain_instance(
                text_instance=text,
                classifier_fn=predict_proba_fn,
                labels=[target_class_idx],
                num_features=top_k,
                num_samples=num_samples,
            )

            weights_list = exp.as_list(label=target_class_idx)

            features = []
            for word, weight in weights_list:
                clean_word = word.strip()
                if not clean_word:
                    continue

                # Positive weight pushes toward predicted class, negative pushes away
                if predicted_label != AttackCategory.BENIGN.value:
                    direction = "attack" if weight > 0 else "benign"
                else:
                    direction = "benign" if weight > 0 else "attack"

                features.append({
                    "feature": clean_word,
                    "weight": round(abs(weight), 4),
                    "raw_weight": round(weight, 4),
                    "direction": direction,
                })

            return {"features": features, "explanation_method": "lime", "error": None}

        except Exception as e:
            logger.warning(f"LIME explanation generation failed, falling back to TF-IDF weights: {e}", exc_info=True)
            feats = cls._fallback_tfidf_explain(text, predicted_label, vectorizer, classifier, label_encoder, top_k)
            return {"features": feats, "explanation_method": "tfidf_fallback", "error": f"{type(e).__name__}: {e}"}

    @classmethod
    def explain_prediction(
        cls,
        text: str,
        predicted_label: str,
        vectorizer: Any,
        classifier: Any,
        label_encoder: Any,
        top_k: int = 6,
        num_samples: int = 100
    ) -> List[Dict[str, Any]]:
        """Run LIME text perturbation to generate exact token importance weights."""
        res = cls.explain_with_metadata(
            text=text,
            predicted_label=predicted_label,
            vectorizer=vectorizer,
            classifier=classifier,
            label_encoder=label_encoder,
            top_k=top_k,
            num_samples=num_samples,
        )
        return res["features"]

    @classmethod
    def _fallback_tfidf_explain(
        cls,
        text: str,
        predicted_label: str,
        vectorizer: Any,
        classifier: Any,
        label_encoder: Any,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Fast fallback using direct TF-IDF feature weight alignment."""
        try:
            classes = list(label_encoder.classes_)
            class_idx = classes.index(predicted_label)
            X = vectorizer.transform([text])
            if X.nnz == 0:
                return []

            feature_names = []
            for name, trans in vectorizer.transformer_list:
                feature_names.extend(trans.get_feature_names_out())

            non_zero_indices = X.indices
            non_zero_values = X.data
            class_coefs = classifier.coef_[class_idx]

            contributions = []
            for idx, val in zip(non_zero_indices, non_zero_values):
                weight = float(val * class_coefs[idx])
                feat_name = feature_names[idx].strip()
                if len(feat_name) < 2:
                    continue

                direction = "attack" if predicted_label != AttackCategory.BENIGN.value else "benign"
                if weight < 0:
                    direction = "benign" if direction == "attack" else "attack"

                contributions.append({
                    "feature": feat_name,
                    "weight": round(abs(weight), 4),
                    "raw_weight": round(weight, 4),
                    "direction": direction,
                })

            contributions.sort(key=lambda x: x["raw_weight"], reverse=True)
            return [
                {"feature": it["feature"], "weight": it["weight"], "direction": it["direction"]}
                for it in contributions[:top_k]
            ]
        except Exception:
            return []

```

# PART B — Questions (1 & 3; see `TRANSFORMER_3.md` for full Q2 grep index)

## Question 1 — What exact code produced `backend/reports/module12_eval.md`? Is there a CLI command to score a new folder of `val_probs.csv` + `test_probs.csv` without retraining TF-IDF or overwriting existing reports?

### What produced `backend/reports/module12_eval.md`
1. `backend/app/ml/retrain_v3.py:434-435` — `if __name__ == "__main__": main()` calls `main()` (`:430-431`) → `run_module12()` (`:325-427`).
2. Inside `run_module12()`:
   - Loads `splits_v3/{train_real,train_real_plus_synth,val,test}.csv` (`:339-343`).
   - Runs read-only Layer 1 rule engine on `val` and `test` via `run_rule_engine_cache()` (`:345-346`, defined at `eval_probs.py:278`) and computes val rule stats via `evaluate_val_rules()` (`:347`, defined at `eval_probs.py:302`).
   - Trains `tfidf_real` and `tfidf_real_synth` binary TF-IDF+LogReg baselines (`:351-365`) and evaluates each via `evaluate_candidate()` (`eval_probs.py:393`).
   - Scores legacy `variant_b` and `v2` `.joblib` models read-only (`:367-409`) as reference entries (`reference_only=True`).
   - Trains 10-class `multiclass_v3` candidate (`:411`).
   - Assembles `report` dict (`:413-420`) and calls `write_reports(report, reports_dir)` (`:421`, imported from `app.ml.eval_probs:37`).
3. `backend/app/ml/eval_probs.py:581-598` — `write_reports()` calls `render_markdown_report(report)` (`:478`) and writes `reports_dir / "module12_eval.json"` and `reports_dir / "module12_eval.md"` (asserting each is `< 1_000_000` bytes).

### Is there a command to score a new `val_probs.csv` + `test_probs.csv` folder without retraining TF-IDF or overwriting `module12_eval.*`?
- **NO.** There is **no CLI entrypoint** for scoring precomputed probability CSVs:
  - `backend/app/ml/eval_probs.py` has **no** `argparse` and **no** `if __name__ == "__main__"`.
  - `backend/app/ml/retrain_v3.py:430-435` accepts **no** CLI arguments; running it always retrains `tfidf_real`, `tfidf_real_synth`, and `multiclass_v3`, and overwrites `backend/reports/module12_eval.json` and `backend/reports/module12_eval.md`.
- **What *is* available in Python (importable, no torch needed):**
  - `eval_probs.py` exports `run_rule_engine_cache()` (`:278`), `evaluate_val_rules()` (`:302`), `evaluate_candidate()` (`:393`), `render_markdown_report()` (`:478`), and `write_reports()` (`:581`).
  - Note: `write_reports(report, reports_dir)` (`:581-585`) **hardcodes** the output filenames `module12_eval.json` and `module12_eval.md` inside `reports_dir`. To avoid overwriting `backend/reports/module12_eval.*`, either pass a **different** `reports_dir` or serialize `evaluate_candidate(...)` output directly to a custom filename.
- **Note on `backend/app/ml/` CLI scripts:** Checked all `.py` files in `backend/app/ml/`; only `build_splits_v3.py:750-753` uses `argparse` (`--seed`, `--synth-ratio`, `--reserve-count`). All others (`retrain_v3.py`, `evaluate.py`, `evaluate_final.py`, `evaluate_layer2_final.py`, `sweep_threshold.py`, `threshold_cal_v2.py`, `train*.py`, etc.) have bare `if __name__ == "__main__":` blocks with no CLI flags.

## Question 3 — Which tests would be affected if the binary model became a transformer?

*(Checked via grep across all 24 `test_*.py` files in `backend/app/tests/` for `ml_predictor`, `ml_classifier_service`, `firewall_service`, `/api/firewall`, `/api/llm/chat`, `artifacts_binary`, `DEFAULT_ML_THRESHOLD`, `REVIEW_THRESHOLD`, `BINARY_MODEL_VARIANT`, `explain`, and `preprocess_for_ml`.)*

### A. Directly affected (unit/integration assertions or mocking contracts)
1. **`backend/app/tests/test_ml_classifier.py`**
   - `:8` (`test_ml_model_loaded`) — checks `ml_classifier_service.get_metadata()` has `"version"` and `"accuracy"` (still reads `ml_predictor.metadata`, so affected only if `metadata` schema changes or binary metadata replaces it).
   - `:16`, `:30`, `:37`, `:44` — call real `ml_classifier_service.predict()` (latency increases; classification assertions check `label` and `confidence` from 10-class model).
   - `:42-53` (`test_ml_feature_explainability`) — asserts `explanation_method in ("lime", "tfidf_fallback")` (`:52`). Fails if a transformer introduces a new `explanation_method` (e.g. `"transformer_lime"` / `"attention"` / `None`).
   - `:55-68` (`test_lime_fallback_logs_warning`) — monkeypatches `FeatureExplainer.get_lime_explainer` (`:62`) and asserts `explanation_method == "tfidf_fallback"` (`:66`). Fails if transformer path skips `FeatureExplainer` or changes fallback name.
   - `:70-85` (`test_ml_unloaded_fallback_fails_closed`) — monkeypatches `ml_predictor._is_loaded`, `ml_predictor.classifier`, `ml_predictor.load_artifacts` (`:74-76`); asserts `p_attack == 0.60` (`:81`), `model_version == "fallback-unloaded"` (`:82`), and `decide(...) == "REVIEW"` (`:85`). Breaks if binary-model-unload fallback differs or `DEFAULT_ML_THRESHOLD <= 0.60` (which turns `0.60` into `BLOCK` instead of `REVIEW`).

### B. Affected indirectly (live Layer 2 inference — verdicts, thresholds, or CPU latency)
2. **`backend/app/tests/test_decision_consistency.py`**
   - `:71-88` (`test_evaluate_and_firewall_service_parity_30_prompts`) — runs **60 live pipeline calls** (30 prompts × `evaluate_sample` + `firewall_service.analyze_prompt`). Slow on CPU if transformer + LIME run per prompt; fails parity if transformer preprocessing (`normalize_preserve_case` vs `preprocess_for_ml`) or non-determinism causes `evaluate_sample` and `firewall_service` to disagree.
   - Pure unit tests (`:49-68`) are unaffected unless `compute_p_attack()` contract changes.
3. **`backend/app/tests/test_firewall_pipeline.py`**
   - `:10-23` (`test_firewall_allows_benign_prompt`) — live inference; asserts `ALLOW`, `BENIGN`, `risk_score < 0.50`.
   - `:25-40`, `:42-52`, `:54-62` — live inference; attack prompts also hit blocking Layer 1 rules, though `risk_score >= 0.70` and latency are still exercised.
4. **`backend/app/tests/test_api.py`**
   - `:31-49` (`test_api_firewall_analyze`), `:54-68` (`test_api_firewall_analyze_batch`), `:73-90` (`test_api_llm_chat_gateway`), `:164-191` (`test_api_llm_chat_multi_turn_blocks_earlier_attack`), `:194-221` (`test_api_llm_chat_multi_turn_allows_benign_conversation`) — all run unstubbed live Layer 2 inference. Sensitive to benign false positives (`REVIEW`/`BLOCK` if transformer scores benign queries >= `0.50` or threshold shifts) and batch latency.
5. **`backend/app/tests/test_session_risk.py`**
   - `:21-22` — hardcodes `DecisionThresholds(block_threshold=0.70, review_threshold=0.50, ...)`; unaffected unless `decide()` signature changes.
   - `:99-118` — stubs `ml_classifier_service.predict` with scripted `p_attack` (`0.10`, `0.30`, `0.90`, etc.); unaffected unless `predict()` dict contract changes or `DEFAULT_ML_THRESHOLD`/`REVIEW_THRESHOLD` shifts relative to `0.30`/`0.50`/`0.70`/`0.90`.
   - `:210-236` (`test_chat_stateful_mode_inspects_only_latest_turn`) and `:239-256` (`test_chat_legacy_mode_assigns_one_conversation_id_to_all_turns`) — **unstubbed** live calls to `/api/llm/chat`.
   - `:267-270` (`test_product_default_floor_is_conservative`) — asserts `Settings.model_fields["SESSION_NOISE_FLOOR"].default == 0.50`; fails if `SESSION_NOISE_FLOOR` is retuned for transformer probability calibration.
6. **`backend/app/tests/test_connection_layer.py`**
   - `:118-132` — calls `/api/firewall/analyze` on benign prompts (live Layer 2; tests concurrent/connection behavior — sensitive to thread-safety and CPU latency of a PyTorch/ONNX transformer under `run_in_threadpool`).
7. **`backend/app/tests/test_datetime_types.py`**
   - `:135-136` — calls `/api/firewall/analyze` on `"Explain merge sort."` (live Layer 2 latency/decision).
8. **`backend/app/tests/test_llm_logging.py`**
   - `:6`, `:26`, `:49` — calls `/api/firewall/analyze` on benign and attack prompts (live Layer 2; checks `llm_called`/`llm_provider`/`llm_model` logging).

### C. Affected only if 10-class model / `preprocess_for_ml` / registry also changes (unaffected by binary-only swap)
- **`backend/app/tests/test_normalizer.py:67-76`** — tests `preprocess_for_ml()` lowercasing behavior (safe if `normalize_preserve_case` is added separately instead of changing `preprocess_for_ml`).
- **`backend/app/tests/test_continuous_learning.py`** — tests 10-class `artifacts/` TF-IDF retraining (`build_vectorizer`, `joblib.dump`, `ml_classifier_service.reload`); binary model is untouched by continuous learning.
- **`backend/app/tests/test_model_registry.py`** — tests `model_metadata` registry & migration `0003` (`tfidf-logreg` synthetic rows, mocks `ml_classifier_service.reload`).
- **`backend/app/tests/test_datasets_models.py`** — tests dataset upload/validate & `/api/models` listing using synthetic `"tfidf-logreg"` row.
- **`backend/app/tests/test_health.py`** — asserts `/api/health/components` contains `database`, `rule_engine`, `ml_classifier` keys (safe unless keys renamed).
- **`backend/app/tests/test_eval_probs.py`**, **`test_retrain_v3.py`**, **`test_build_splits_v3.py`**, **`test_multiclass_review.py`**, **`test_rule_engine.py`**, **`test_database_url.py`**, **`test_db_health_report.py`**, **`test_integrity.py`**, **`test_migrations.py`**, **`test_ops_module8.py`**, **`test_startup_security.py`** — no `ml_predictor` / live Layer 2 inference references found in grep.

# PART C — This Laptop's Hardware & Local Python ML Packages

## C.1 Hardware, OS & Disk (Exact Command Output)
```text
=== OS ===
Caption        : Microsoft Windows 11 Home Single Language
Version        : 10.0.26300
BuildNumber    : 26300
OSArchitecture : 64-bit
TotalRAM_GB    : 15.68
FreeRAM_GB     : 6.4

=== CPU ===
Name                      : 12th Gen Intel(R) Core(TM) i5-12450H
NumberOfCores             : 8
NumberOfLogicalProcessors : 12
MaxClockSpeed             : 2000

=== GPU (Win32_VideoController) ===
Name          : Intel(R) UHD Graphics
AdapterRAM_MB : 1024
DriverVersion : 31.0.101.4502

Name          : NVIDIA GeForce RTX 3050 Laptop GPU
AdapterRAM_MB : 4095
DriverVersion : 32.0.16.1091

=== GPU (nvidia-smi) ===
NVIDIA GeForce RTX 3050 Laptop GPU, 610.91, 4096 MiB, 3962 MiB
(CUDA UMD Version reported by nvidia-smi: 13.3)

=== DISKS ===
DeviceID VolumeName SizeGB FreeGB
-------- ---------- ------ ------
C:       Windows    251.31  32.01
D:       New Volume 223.62 179.97
```
*(Note: `FreeRAM_GB` of `6.4` was a live snapshot at `2026-12-22 15:04 IST`.)*

## C.2 Are `torch`, `transformers`, or `onnxruntime` installed in any local environment?

| Local Environment | Path | `torch` | `transformers` | `onnxruntime` | Other Related Packages |
|---|---|---|---|---|---|
| Project venv (`backend/.venv`) | `c:\Users\Anjith S\Desktop\PI_fireWall\backend\.venv` | **NOT installed** | **NOT installed** | **NOT installed** | `safetensors`, `accelerate`, `tokenizers`, `psutil` all **NOT installed** |
| User venv (`~/venv`) | `C:\Users\Anjith S\venv` (Python 3.11.9) | **NOT installed** | **NOT installed** | **NOT installed** | `safetensors`, `accelerate`, `tokenizers` **NOT installed** |
| Python 3.10 global | `C:\Users\Anjith S\AppData\Local\Programs\Python\Python310` | **`2.10.0+cpu` (`cuda=False`)** | **`5.1.0`** | **NOT installed** | `safetensors=0.7.0`, `tokenizers=0.22.2` |
| Python 3.11 global (WindowsApps cache) | `C:\Users\Anjith S\AppData\Local\Packages\PythonSoftwareFoundation.Python.3.11_...\LocalCache\local-packages\Python311` | **`2.10.0+cpu` (`cuda=False`)** | **NOT installed** | **NOT installed** | `safetensors=0.7.0` |
| Python 3.14 global | `C:\Users\Anjith S\AppData\Local\Programs\Python\Python314` | **`2.10.0+cpu` (`cuda=False`)** | **NOT installed** | **NOT installed** | — |

- `conda`, `mamba`, `poetry`, `uv`, and `pyenv` are **not installed** on PATH.
- `C:\Users\Anjith S\AppData\Roaming\Python` does **not** exist.
- Key takeaway: although the laptop has an **NVIDIA GeForce RTX 3050 Laptop GPU (4 GB VRAM)**, every local `torch` installation found is **CPU-only (`2.10.0+cpu`, `cuda=False`)**, and `backend/.venv` has none of `torch`/`transformers`/`onnxruntime`. `onnxruntime` is **not installed anywhere** checked. (No other drives/custom folders outside standard locations were scanned.)

