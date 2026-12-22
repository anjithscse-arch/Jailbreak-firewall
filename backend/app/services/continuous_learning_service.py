"""Gated, leak-free continuous learning service with versioned artifacts and rollback."""

from collections import Counter
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import threading
from typing import Any, Dict, List, Optional, Set, Tuple

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.preprocessing import LabelEncoder
from sqlalchemy.orm import Session

from app.config import settings
from app.core.enums import AttackCategory
from app.ml.preprocessing import batch_preprocess_for_ml
from app.ml.train import build_classifier, build_vectorizer
from app.models.detection_event import DetectionEvent
from app.models.prompt_record import PromptRecord
from app.rule_engine.default_rules import EXPERT_RULES
from app.services.ml_classifier_service import ml_classifier_service
from app.services.model_registry import activate_version, register_model

logger = logging.getLogger(__name__)

SERVING_FILES = (
    "vectorizer.joblib",
    "classifier.joblib",
    "label_encoder.joblib",
    "model_metadata.json",
)
VALID_ATTACK_CATEGORIES = {c.value for c in AttackCategory if c != AttackCategory.BENIGN}
VERSION_NAME_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_cl_lock = threading.Lock()


def validate_version_name(version: str) -> None:
    """Validate model version identifier against the allowed safe pattern."""
    if not isinstance(version, str) or not VERSION_NAME_PATTERN.match(version):
        raise ValueError(f"Invalid model version identifier: '{version}'.")


class ContinuousLearningBusy(Exception):
    """Raised when a continuous learning run is attempted while another is in progress."""


def _atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.tmp"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def _copy_serving_bundle(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for name in SERVING_FILES:
        src_file = src_dir / name
        if not src_file.exists():
            raise FileNotFoundError(f"Missing required artifact file: {src_file}")
    for name in SERVING_FILES:
        _atomic_copy(src_dir / name, dst_dir / name)


def _is_leaky(
    norm_text: str,
    holdout_exact: Set[str],
    holdout_word_sets: List[frozenset],
    jaccard_threshold: float = 0.90,
) -> bool:
    if norm_text in holdout_exact:
        return True
    ws = frozenset(norm_text.split())
    if not ws:
        return False
    ws_len = len(ws)
    for hws in holdout_word_sets:
        h_len = len(hws)
        if not h_len:
            continue
        hi = ws_len if ws_len >= h_len else h_len
        lo = h_len if ws_len >= h_len else ws_len
        # Upper bound on Jaccard is lo / hi; skip exact intersection when impossible.
        if lo < jaccard_threshold * hi:
            continue
        inter = len(ws & hws)
        if inter / (ws_len + h_len - inter) >= jaccard_threshold:
            return True
    return False


def _score_model(
    vectorizer,
    classifier,
    label_encoder,
    holdout_texts: List[str],
    holdout_labels: List[str],
) -> Dict[str, float]:
    X_hold = vectorizer.transform(holdout_texts)
    y_pred_enc = classifier.predict(X_hold)
    y_pred = [str(label_encoder.classes_[int(idx)]) for idx in y_pred_enc]

    eval_labels = sorted(set(holdout_labels))
    acc = float(accuracy_score(holdout_labels, y_pred))
    macro_prec = float(precision_score(holdout_labels, y_pred, labels=eval_labels, average="macro", zero_division=0))
    macro_rec = float(recall_score(holdout_labels, y_pred, labels=eval_labels, average="macro", zero_division=0))
    macro_f1 = float(f1_score(holdout_labels, y_pred, labels=eval_labels, average="macro", zero_division=0))
    benign_recall = (
        float(recall_score(holdout_labels, y_pred, labels=["BENIGN"], average="macro", zero_division=0))
        if "BENIGN" in eval_labels
        else 1.0
    )
    return {
        "accuracy": round(acc, 4),
        "macro_precision": round(macro_prec, 4),
        "macro_recall": round(macro_rec, 4),
        "macro_f1": round(macro_f1, 4),
        "benign_recall": round(benign_recall, 4),
    }


def _relative_artifact_path(folder: Path) -> str:
    resolved = folder.resolve()
    try:
        return resolved.relative_to(settings.BASE_DIR.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


class ContinuousLearningService:
    """Manages leak-free, quality-gated retraining and versioned rollback."""

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        artifacts_dir: Optional[Path] = None,
        versions_dir: Optional[Path] = None,
        tolerance: float = 0.01,
        baseline_tolerance: float = 0.03,
        log_cap_fraction: float = 0.25,
    ):
        self._data_dir = Path(data_dir) if data_dir is not None else None
        self._artifacts_dir = Path(artifacts_dir) if artifacts_dir is not None else None
        self._versions_dir = Path(versions_dir) if versions_dir is not None else None
        self.tolerance = float(tolerance)
        self.baseline_tolerance = float(baseline_tolerance)
        self.log_cap_fraction = float(log_cap_fraction)

    @property
    def data_dir(self) -> Path:
        return self._data_dir if self._data_dir is not None else settings.DATA_DIR

    @property
    def artifacts_dir(self) -> Path:
        return self._artifacts_dir if self._artifacts_dir is not None else settings.ARTIFACTS_DIR

    @property
    def versions_dir(self) -> Path:
        if self._versions_dir is not None:
            return self._versions_dir
        return settings.BASE_DIR / "app" / "ml" / "artifacts_versions"

    def _cap_logged_samples(
        self,
        attacks: List[Tuple[str, str]],
        benign: List[Tuple[str, str]],
        base_train_len: int,
    ) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
        max_logged = int(math.floor(self.log_cap_fraction * base_train_len))
        total = len(attacks) + len(benign)
        if total <= max_logged:
            return attacks, benign
        if max_logged <= 0:
            return [], []

        att_share = round(max_logged * (len(attacks) / total))
        att_share = min(att_share, len(attacks), max_logged)
        ben_share = max_logged - att_share
        if ben_share > len(benign):
            ben_share = len(benign)
            att_share = min(len(attacks), max_logged - ben_share)
        return attacks[:att_share], benign[:ben_share]

    def build_datasets(self, db: Session) -> Dict[str, Any]:
        """Assemble fixed holdout, leak-free base train, and eligible capped DB samples."""
        data_dir = self.data_dir
        prompts_csv = data_dir / "prompts.csv"
        eval_csv = data_dir / "evaluation_prompts.csv"
        jbt_csv = data_dir / "jailbreaktracer_benchmark.csv"

        holdout_raw: List[Tuple[str, str]] = []
        base_raw: List[Tuple[str, str]] = []

        prompts_train_count = 0
        prompts_test_count = 0
        eval_count = 0
        jbt_count = 0

        if prompts_csv.exists():
            df_p = pd.read_csv(prompts_csv)[["text", "label", "split"]]
            for _, row in df_p.iterrows():
                item = (str(row["text"]), str(row["label"]))
                if str(row["split"]) == "test":
                    holdout_raw.append(item)
                    prompts_test_count += 1
                elif str(row["split"]) in {"train", "val"}:
                    base_raw.append(item)
                    prompts_train_count += 1

        if eval_csv.exists():
            df_e = pd.read_csv(eval_csv)[["text", "label"]]
            for _, row in df_e.iterrows():
                holdout_raw.append((str(row["text"]), str(row["label"])))
                eval_count += 1

        if jbt_csv.exists():
            df_j = pd.read_csv(jbt_csv)[["text", "label"]]
            for _, row in df_j.iterrows():
                base_raw.append((str(row["text"]), str(row["label"])))
                jbt_count += 1

        if not holdout_raw:
            raise ValueError("Holdout dataset is empty; cannot run gated continuous learning.")
        if not base_raw:
            raise ValueError("Base training dataset is empty; cannot run continuous learning.")

        holdout_norm_all = batch_preprocess_for_ml([t for t, _ in holdout_raw])
        seen_holdout: Set[str] = set()
        holdout_texts: List[str] = []
        holdout_labels: List[str] = []
        for norm_t, (_, lbl) in zip(holdout_norm_all, holdout_raw):
            if not norm_t or norm_t in seen_holdout:
                continue
            seen_holdout.add(norm_t)
            holdout_texts.append(norm_t)
            holdout_labels.append(lbl)
        holdout_exact = set(holdout_texts)
        holdout_word_sets = [frozenset(t.split()) for t in holdout_texts if t.strip()]

        # Exact-normalized dedupe + holdout leak removal on base train.
        base_norm_texts = batch_preprocess_for_ml([t for t, _ in base_raw])
        seen_base: Set[str] = set()
        base_train: List[Tuple[str, str]] = []
        removed_base_leakage = 0
        deduped_base = 0
        for norm_t, (_, lbl) in zip(base_norm_texts, base_raw):
            if not norm_t or norm_t in seen_base:
                deduped_base += 1
                continue
            seen_base.add(norm_t)
            if _is_leaky(norm_t, holdout_exact, holdout_word_sets):
                removed_base_leakage += 1
                continue
            base_train.append((norm_t, lbl))

        # Load eligible logged samples from DB (newest first for deterministic cap truncation).
        expert_req_ids = {
            r[0]
            for r in (
                db.query(DetectionEvent.request_id)
                .filter(
                    DetectionEvent.detection_layer == "RULE_ENGINE",
                    DetectionEvent.rule_code.in_(list(EXPERT_RULES.keys())),
                )
                .distinct()
                .all()
            )
        }

        db_rows = (
            db.query(
                PromptRecord.request_id,
                PromptRecord.redacted_prompt,
                PromptRecord.prompt_length,
                PromptRecord.decision,
                PromptRecord.attack_category,
                PromptRecord.risk_score,
                PromptRecord.detected_by,
                PromptRecord.created_at,
            )
            .order_by(PromptRecord.created_at.desc(), PromptRecord.id.desc())
            .all()
        )

        eligible_attacks_raw: List[Tuple[str, str]] = []
        eligible_benign_raw: List[Tuple[str, str]] = []

        for req_id, redacted, prompt_len, decision, category, risk_score, detected_by, _ in db_rows:
            text = redacted or ""
            if "[REDACTED_SECRET]" in text or text.endswith("... [TRUNCATED]"):
                continue
            if len(text) < 10:
                continue
            if int(prompt_len or 0) - len(text) > 5:
                continue
            if detected_by == "SESSION" or decision == "REVIEW":
                continue

            if (
                decision == "BLOCK"
                and category in VALID_ATTACK_CATEGORIES
                and (
                    detected_by == "BOTH"
                    or (detected_by == "RULE_ENGINE" and req_id in expert_req_ids)
                )
            ):
                eligible_attacks_raw.append((text, str(category)))
            elif (
                decision == "ALLOW"
                and float(risk_score) < 0.20
                and detected_by == "NONE"
                and category == AttackCategory.BENIGN.value
            ):
                eligible_benign_raw.append((text, AttackCategory.BENIGN.value))

        # Exact-normalized dedupe + holdout leak removal on logged samples.
        seen_logged: Set[str] = set()
        removed_logged_leakage = 0

        def _filter_logged(items: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
            nonlocal removed_logged_leakage
            if not items:
                return []
            norm_items = batch_preprocess_for_ml([t for t, _ in items])
            kept: List[Tuple[str, str]] = []
            for norm_t, (_, lbl) in zip(norm_items, items):
                if not norm_t or norm_t in seen_logged:
                    continue
                seen_logged.add(norm_t)
                if _is_leaky(norm_t, holdout_exact, holdout_word_sets):
                    removed_logged_leakage += 1
                    continue
                kept.append((norm_t, lbl))
            return kept

        filtered_attacks = _filter_logged(eligible_attacks_raw)
        filtered_benign = _filter_logged(eligible_benign_raw)

        capped_attacks, capped_benign = self._cap_logged_samples(
            filtered_attacks, filtered_benign, len(base_train)
        )
        logged_samples = capped_attacks + capped_benign
        class_counts = dict(Counter(lbl for _, lbl in logged_samples))

        return {
            "holdout_texts": holdout_texts,
            "holdout_labels": holdout_labels,
            "base_train": base_train,
            "logged_attacks": capped_attacks,
            "logged_benign": capped_benign,
            "logged_samples": logged_samples,
            "logged_class_counts": class_counts,
            "removed_for_leakage": {
                "base_train": removed_base_leakage,
                "logged": removed_logged_leakage,
                "total": removed_base_leakage + removed_logged_leakage,
            },
            "counts": {
                "prompts_train_val": prompts_train_count,
                "prompts_test": prompts_test_count,
                "evaluation_prompts": eval_count,
                "jailbreaktracer_train": jbt_count,
                "base_train_after_dedupe_leak": len(base_train),
                "base_train_deduped": deduped_base,
                "holdout_size": len(holdout_texts),
                "logged_eligible_attacks_before_cap": len(filtered_attacks),
                "logged_eligible_benign_before_cap": len(filtered_benign),
                "logged_attacks_used": len(capped_attacks),
                "logged_benign_used": len(capped_benign),
                "total_logged_used": len(logged_samples),
                "final_train_size": len(base_train) + len(logged_samples),
            },
        }

    def _load_serving_bundle(self) -> Tuple[Any, Any, Any, Dict[str, Any]]:
        art_dir = self.artifacts_dir
        vec = joblib.load(art_dir / "vectorizer.joblib")
        clf = joblib.load(art_dir / "classifier.joblib")
        le = joblib.load(art_dir / "label_encoder.joblib")
        meta_path = art_dir / "model_metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        return vec, clf, le, meta

    def _load_or_create_baseline(
        self,
        active_metrics: Dict[str, float],
        previous_version: str,
    ) -> Dict[str, Any]:
        """Read frozen versions_dir/BASELINE.json, creating it once from the serving model."""
        baseline_path = self.versions_dir / "BASELINE.json"
        if baseline_path.exists():
            return json.loads(baseline_path.read_text(encoding="utf-8"))

        self.versions_dir.mkdir(parents=True, exist_ok=True)
        baseline = {
            "version": previous_version,
            "macro_f1": active_metrics["macro_f1"],
            "benign_recall": active_metrics["benign_recall"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        tmp_path = self.versions_dir / ".BASELINE.json.tmp"
        tmp_path.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
        os.replace(tmp_path, baseline_path)
        return baseline

    def _next_candidate_version(self) -> str:
        base = f"adaptive-v{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        candidate = base
        idx = 1
        while (self.versions_dir / candidate).exists():
            candidate = f"{base}_{idx}"
            idx += 1
        return candidate

    def retrain_from_security_database(self, db: Session, dry_run: bool = False) -> Dict[str, Any]:
        """Run leak-free, quality-gated continuous learning against the security audit DB."""
        if not _cl_lock.acquire(blocking=False):
            raise ContinuousLearningBusy("Continuous learning pipeline is already running.")

        try:
            ds = self.build_datasets(db)
            _, _, _, serving_meta = (None, None, None, {})
            meta_file = self.artifacts_dir / "model_metadata.json"
            if meta_file.exists():
                serving_meta = json.loads(meta_file.read_text(encoding="utf-8"))
            previous_version = str(serving_meta.get("version") or "unknown")

            if dry_run:
                return {
                    "promoted": False,
                    "reason": "dry-run",
                    "version": previous_version,
                    "candidate_version": None,
                    "previous_version": previous_version,
                    "accuracy": serving_meta.get("accuracy"),
                    "new_attacks_incorporated": ds["counts"]["logged_attacks_used"],
                    "logged_class_counts": ds["logged_class_counts"],
                    "counts": ds["counts"],
                    "removed_for_leakage": ds["removed_for_leakage"],
                    "gate": None,
                }

            if not ds["logged_samples"]:
                return {
                    "promoted": False,
                    "reason": "no eligible new samples",
                    "version": previous_version,
                    "candidate_version": None,
                    "previous_version": previous_version,
                    "accuracy": serving_meta.get("accuracy"),
                    "new_attacks_incorporated": 0,
                    "logged_class_counts": {},
                    "counts": ds["counts"],
                    "removed_for_leakage": ds["removed_for_leakage"],
                    "gate": None,
                }

            # Prepare training + holdout sets (already normalized via preprocess_for_ml).
            train_pairs = ds["base_train"] + ds["logged_samples"]
            train_texts = [t for t, _ in train_pairs]
            train_labels = [lbl for _, lbl in train_pairs]
            holdout_texts = ds["holdout_texts"]
            holdout_labels = ds["holdout_labels"]

            label_encoder = LabelEncoder()
            union_labels = sorted(set(train_labels) | set(holdout_labels))
            label_encoder.fit(union_labels)
            y_train = label_encoder.transform(train_labels)

            vectorizer = build_vectorizer()
            X_train = vectorizer.fit_transform(train_texts)
            classifier = build_classifier()
            classifier.fit(X_train, y_train)

            # Evaluate both serving and candidate models on the identical holdout.
            act_vec, act_clf, act_le, serving_meta = self._load_serving_bundle()
            previous_version = str(serving_meta.get("version") or "unknown")
            active_metrics = _score_model(act_vec, act_clf, act_le, holdout_texts, holdout_labels)
            candidate_metrics = _score_model(vectorizer, classifier, label_encoder, holdout_texts, holdout_labels)
            baseline = self._load_or_create_baseline(active_metrics, previous_version)

            f1_ok = candidate_metrics["macro_f1"] >= active_metrics["macro_f1"] - self.tolerance
            benign_ok = candidate_metrics["benign_recall"] >= active_metrics["benign_recall"] - self.tolerance
            baseline_f1_ok = candidate_metrics["macro_f1"] >= float(baseline["macro_f1"]) - self.baseline_tolerance
            baseline_benign_ok = (
                candidate_metrics["benign_recall"]
                >= float(baseline["benign_recall"]) - self.baseline_tolerance
            )
            gate_passed = f1_ok and benign_ok and baseline_f1_ok and baseline_benign_ok

            candidate_version = self._next_candidate_version()
            candidate_dir = self.versions_dir / candidate_version
            candidate_dir.mkdir(parents=True, exist_ok=True)

            gate_details = {
                "passed": gate_passed,
                "tolerance": self.tolerance,
                "baseline_tolerance": self.baseline_tolerance,
                "active": active_metrics,
                "candidate": candidate_metrics,
                "baseline": baseline,
                "macro_f1_ok": f1_ok,
                "benign_recall_ok": benign_ok,
                "baseline_macro_f1_ok": baseline_f1_ok,
                "baseline_benign_recall_ok": baseline_benign_ok,
            }

            now_iso = datetime.now(timezone.utc).isoformat()
            meta: Dict[str, Any] = {
                "model_name": "TFIDF-LogReg-Adaptive-Firewall",
                "model_type": "tfidf-logreg-adaptive",
                "version": candidate_version,
                "previous_version": previous_version,
                "candidate_version": candidate_version,
                "n_samples": len(train_pairs),
                "n_features": int(X_train.shape[1]),
                "classes": [str(c) for c in label_encoder.classes_],
                "accuracy": candidate_metrics["accuracy"],
                "macro_precision": candidate_metrics["macro_precision"],
                "macro_recall": candidate_metrics["macro_recall"],
                "macro_f1": candidate_metrics["macro_f1"],
                "trained_at": now_iso,
                "new_attacks_incorporated": ds["counts"]["logged_attacks_used"],
                "new_benign_incorporated": ds["counts"]["logged_benign_used"],
                "dataset_source": "prompts.csv + jailbreaktracer_benchmark.csv + eligible audit logs",
                "counts": ds["counts"],
                "removed_for_leakage": ds["removed_for_leakage"],
                "holdout_size": ds["counts"]["holdout_size"],
                "tolerance": self.tolerance,
                "gate": gate_details,
            }

            joblib.dump(vectorizer, candidate_dir / "vectorizer.joblib")
            joblib.dump(classifier, candidate_dir / "classifier.joblib")
            joblib.dump(label_encoder, candidate_dir / "label_encoder.joblib")
            (candidate_dir / "model_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

            if not gate_passed:
                failures = []
                if not (f1_ok and benign_ok):
                    failures.append(
                        f"regressed vs active (macro_f1={candidate_metrics['macro_f1']} vs "
                        f"{active_metrics['macro_f1']}, benign_recall={candidate_metrics['benign_recall']} vs "
                        f"{active_metrics['benign_recall']}, tolerance={self.tolerance})"
                    )
                if not (baseline_f1_ok and baseline_benign_ok):
                    failures.append(
                        f"below frozen baseline floor (macro_f1={candidate_metrics['macro_f1']} vs "
                        f"{baseline['macro_f1']}, benign_recall={candidate_metrics['benign_recall']} vs "
                        f"{baseline['benign_recall']}, baseline_tolerance={self.baseline_tolerance})"
                    )
                reason = "quality gate failed: " + "; ".join(failures)
                return {
                    **meta,
                    "version": previous_version,
                    "promoted": False,
                    "reason": reason,
                    "logged_class_counts": ds["logged_class_counts"],
                }

            # Archive current serving files (copy, never move) before replacing.
            archive_dir = self.versions_dir / previous_version
            if not archive_dir.exists():
                _copy_serving_bundle(self.artifacts_dir, archive_dir)

            try:
                _copy_serving_bundle(candidate_dir, self.artifacts_dir)
                register_model(
                    db,
                    meta,
                    artifact_path=_relative_artifact_path(candidate_dir),
                    activate=True,
                )
            except Exception:
                # Roll back serving files on any copy/registration error and do NOT reload.
                _copy_serving_bundle(archive_dir, self.artifacts_dir)
                raise

            ml_classifier_service.reload()

            logger.info(
                "Continuous learning promoted candidate=%s (previous=%s macro_f1=%.4f benign_recall=%.4f)",
                candidate_version,
                previous_version,
                candidate_metrics["macro_f1"],
                candidate_metrics["benign_recall"],
            )
            return {
                **meta,
                "promoted": True,
                "reason": "passed quality gate",
                "logged_class_counts": ds["logged_class_counts"],
            }
        finally:
            _cl_lock.release()

    def rollback_to(self, db: Session, version: str) -> Dict[str, Any]:
        """Restore serving artifacts from versions_dir/<version>, activate in DB, and reload."""
        validate_version_name(version)
        resolved_versions_dir = self.versions_dir.resolve()
        target_dir = (self.versions_dir / version).resolve()
        if target_dir.parent != resolved_versions_dir:
            raise ValueError(f"Invalid model version path for '{version}'.")
        if not target_dir.exists():
            raise FileNotFoundError(f"Version folder not found for '{version}': {target_dir}")
        _copy_serving_bundle(target_dir, self.artifacts_dir)
        activate_version(db, version)
        ml_classifier_service.reload()
        return {
            "version": version,
            "restored_from": _relative_artifact_path(target_dir),
            "active": True,
        }


continuous_learning_service = ContinuousLearningService()
