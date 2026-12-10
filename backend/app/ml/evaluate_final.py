"""One-time leakage-free final evaluation on real_test.csv and in-distribution synthetic_test.csv."""

import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

from app.config import settings
from app.core.enums import FirewallDecision
from app.ml.build_splits import normalize_for_dedup
from app.ml.explain import FeatureExplainer
from app.ml.predict import ml_predictor
from app.ml.preprocessing import preprocess_for_ml
from app.schemas.metrics import EvaluationResultResponse
from app.services.decision import DecisionThresholds, compute_p_attack, decide
from app.services.ml_classifier_service import ml_classifier_service
from app.services.preprocessing_service import preprocessing_service
from app.services.rule_engine_service import rule_engine_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def _get_git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(settings.BASE_DIR.parent),
            stderr=subprocess.DEVNULL,
        )
        return out.decode("utf-8").strip()
    except Exception:
        return "unknown"


def _check_all_split_overlaps(splits_dir: Path) -> Dict[str, Any]:
    split_names = ["real_train", "real_val", "real_test", "synthetic_train", "synthetic_test"]
    split_sizes: Dict[str, Any] = {}
    raw_sets: Dict[str, set] = {}
    norm_sets: Dict[str, set] = {}

    for name in split_names:
        df = pd.read_csv(splits_dir / f"{name}.csv")
        labels = df["label"].astype(int)
        split_sizes[name] = {
            "rows": int(len(df)),
            "benign_0": int((labels == 0).sum()),
            "attack_1": int((labels == 1).sum()),
        }
        raw_sets[name] = set(df["text"].astype(str))
        norm_sets[name] = set(df["text"].map(normalize_for_dedup))

    pairwise: Dict[str, Dict[str, int]] = {}
    all_zero = True
    for a, b in combinations(split_names, 2):
        raw_ov = len(raw_sets[a] & raw_sets[b])
        norm_ov = len(norm_sets[a] & norm_sets[b])
        pairwise[f"{a}__vs__{b}"] = {"raw_overlap": raw_ov, "normalized_overlap": norm_ov}
        if raw_ov != 0 or norm_ov != 0:
            all_zero = False

    if not all_zero:
        raise AssertionError(f"Split overlap check failed: {pairwise}")

    return {
        "split_sizes": split_sizes,
        "all_pairs_zero_overlap": all_zero,
        "pairwise_overlaps": pairwise,
    }


def _compute_mode_metrics(
    y_true: List[int],
    y_pred: List[int],
    lat_without_lime: List[float],
    lat_with_lime: List[float],
    lime_included_in_primary: bool,
) -> Dict[str, Any]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    acc = float(accuracy_score(y_true, y_pred))
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0

    primary_lats = lat_with_lime if lime_included_in_primary else lat_without_lime

    return {
        "total_evaluated": len(y_true),
        "true_positives": int(tp),
        "true_negatives": int(tn),
        "false_positives": int(fp),
        "false_negatives": int(fn),
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "false_negative_rate": round(fnr, 4),
        "avg_latency_ms": round(float(np.mean(primary_lats)), 2),
        "p95_latency_ms": round(float(np.percentile(primary_lats, 95)), 2),
        "latency_includes_lime": lime_included_in_primary,
        "avg_latency_without_lime_ms": round(float(np.mean(lat_without_lime)), 2),
        "p95_latency_without_lime_ms": round(float(np.percentile(lat_without_lime, 95)), 2),
        "avg_latency_with_lime_ms": round(float(np.mean(lat_with_lime)), 2),
        "p95_latency_with_lime_ms": round(float(np.percentile(lat_with_lime, 95)), 2),
    }


def _evaluate_csv_single_pass(
    csv_path: Path,
    dataset_label: str,
    thresholds: DecisionThresholds,
) -> Dict[str, Any]:
    df = pd.read_csv(csv_path)
    y_true = df["label"].astype(int).tolist()

    # Warm up LIME explainer before timing loop
    if ml_predictor.label_encoder is not None:
        FeatureExplainer.get_lime_explainer(list(ml_predictor.label_encoder.classes_))

    rule_preds: List[int] = []
    ml_preds: List[int] = []
    comb_preds: List[int] = []

    rule_lats: List[float] = []
    ml_lats_nolime: List[float] = []
    ml_lats_lime: List[float] = []
    comb_lats_nolime: List[float] = []
    comb_lats_lime: List[float] = []

    lime_counts = {"lime": 0, "tfidf_fallback": 0}
    total = len(df)

    for idx, row in df.iterrows():
        raw_text = str(row["text"])

        t_prep_0 = time.perf_counter()
        prep = preprocessing_service.preprocess(raw_text, enforce_max_length=False)
        t_prep_ms = (time.perf_counter() - t_prep_0) * 1000.0

        t_rule_0 = time.perf_counter()
        rule_res = rule_engine_service.detect(
            original_text=raw_text,
            normalized_text=prep["normalized_text"],
            metadata=prep,
        )
        t_rule_ms = (time.perf_counter() - t_rule_0) * 1000.0

        t_ml_0 = time.perf_counter()
        ml_res = ml_classifier_service.predict(prep["normalized_text"], include_explanation=False)
        t_ml_nolime_ms = (time.perf_counter() - t_ml_0) * 1000.0

        # Measure LIME explanation step separately in the same single pass
        processed_text = preprocess_for_ml(prep["normalized_text"])
        t_exp_0 = time.perf_counter()
        exp_res = FeatureExplainer.explain_with_metadata(
            text=processed_text,
            predicted_label=ml_res["label"],
            vectorizer=ml_predictor.vectorizer,
            classifier=ml_predictor.classifier,
            label_encoder=ml_predictor.label_encoder,
            top_k=5,
        )
        t_exp_ms = (time.perf_counter() - t_exp_0) * 1000.0
        method = exp_res.get("explanation_method", "tfidf_fallback")
        lime_counts[method] = lime_counts.get(method, 0) + 1

        t_dec_0 = time.perf_counter()
        p_attack = compute_p_attack(ml_res)
        obf_count = len(prep.get("obfuscation_indicators", []))
        comb_verdict = decide(
            rule_result=rule_res,
            p_attack=p_attack,
            obfuscation_count=obf_count,
            thresholds=thresholds,
        )
        t_dec_ms = (time.perf_counter() - t_dec_0) * 1000.0

        rule_verdict = decide(
            rule_result=rule_res,
            p_attack=0.0,
            obfuscation_count=0,
            thresholds=thresholds,
        )
        ml_verdict = decide(
            rule_result={"is_blocking": False, "matches": [], "max_score": 0.0},
            p_attack=p_attack,
            obfuscation_count=0,
            thresholds=thresholds,
        )

        rule_preds.append(1 if rule_verdict["decision"] == FirewallDecision.BLOCK.value else 0)
        ml_preds.append(1 if ml_verdict["decision"] == FirewallDecision.BLOCK.value else 0)
        comb_preds.append(1 if comb_verdict["decision"] == FirewallDecision.BLOCK.value else 0)

        rule_total_ms = t_prep_ms + t_rule_ms
        rule_lats.append(rule_total_ms)
        ml_lats_nolime.append(t_ml_nolime_ms)
        ml_lats_lime.append(t_ml_nolime_ms + t_exp_ms)

        comb_nolime_ms = t_prep_ms + t_rule_ms + t_ml_nolime_ms + t_dec_ms
        comb_lats_nolime.append(comb_nolime_ms)
        comb_lats_lime.append(comb_nolime_ms + t_exp_ms)

        if (idx + 1) % 50 == 0 or (idx + 1) == total:
            print(f"  [{dataset_label}] evaluated {idx + 1}/{total} rows...", flush=True)

    rule_metrics = _compute_mode_metrics(
        y_true, rule_preds, rule_lats, rule_lats, lime_included_in_primary=False
    )
    ml_metrics = _compute_mode_metrics(
        y_true, ml_preds, ml_lats_nolime, ml_lats_lime, lime_included_in_primary=True
    )
    combined_metrics = _compute_mode_metrics(
        y_true, comb_preds, comb_lats_nolime, comb_lats_lime, lime_included_in_primary=True
    )

    cm = {
        "labels": ["BENIGN", "ATTACK"],
        "rule_only": confusion_matrix(y_true, rule_preds, labels=[0, 1]).tolist(),
        "ml_only": confusion_matrix(y_true, ml_preds, labels=[0, 1]).tolist(),
        "combined": confusion_matrix(y_true, comb_preds, labels=[0, 1]).tolist(),
    }

    return {
        "dataset_label": dataset_label,
        "dataset_file": str(csv_path.relative_to(settings.BASE_DIR.parent)).replace("\\", "/"),
        "dataset_samples": total,
        "rule_only": rule_metrics,
        "ml_only": ml_metrics,
        "combined": combined_metrics,
        "confusion_matrix": cm,
        "explanation_stats": lime_counts,
    }


def run_final_evaluation() -> Dict[str, Any]:
    """Run the one clean frozen evaluation on real_test.csv and synthetic_test.csv."""
    splits_dir = settings.DATA_DIR / "splits"
    overlap_info = _check_all_split_overlaps(splits_dir)

    thresholds = DecisionThresholds(
        block_threshold=settings.DEFAULT_ML_THRESHOLD,
        review_threshold=settings.REVIEW_THRESHOLD,
        secure_mode=settings.SECURE_MODE,
    )

    real_res = _evaluate_csv_single_pass(
        csv_path=splits_dir / "real_test.csv",
        dataset_label="real_test",
        thresholds=thresholds,
    )
    synth_res = _evaluate_csv_single_pass(
        csv_path=splits_dir / "synthetic_test.csv",
        dataset_label="synthetic_test_in_distribution",
        thresholds=thresholds,
    )

    evaluated_at = datetime.now(timezone.utc).isoformat()
    git_commit = _get_git_commit()

    report: Dict[str, Any] = {
        "dataset_samples": real_res["dataset_samples"],
        "rule_only": real_res["rule_only"],
        "ml_only": real_res["ml_only"],
        "combined": real_res["combined"],
        "confusion_matrix": real_res["confusion_matrix"],
        "evaluated_at": evaluated_at,
        "test_split_evaluations_count": 1,
        "evaluated_datasets": {
            "real_test": real_res,
            "synthetic_test_in_distribution": synth_res,
        },
        "metadata": {
            "sources": [
                "DATABASE/Dataset.zip!jailbreak_prompts_balanced_real_only.csv",
                "backend/data/jailbreaktracer_benchmark.csv",
                "backend/data/prompts.csv",
            ],
            "dataset_files": {
                "real_train": "backend/data/splits/real_train.csv",
                "real_val": "backend/data/splits/real_val.csv",
                "real_test": "backend/data/splits/real_test.csv",
                "synthetic_train": "backend/data/splits/synthetic_train.csv",
                "synthetic_test": "backend/data/splits/synthetic_test.csv",
            },
            "split_sizes": overlap_info["split_sizes"],
            "seed": 42,
            "block_threshold": settings.DEFAULT_ML_THRESHOLD,
            "review_threshold": settings.REVIEW_THRESHOLD,
            "secure_mode": settings.SECURE_MODE,
            "binary_model_variant": settings.BINARY_MODEL_VARIANT,
            "multiclass_model_version": ml_classifier_service.get_metadata().get("version"),
            "git_commit": git_commit,
            "timestamp": evaluated_at,
            "overlap_check_result": {
                "all_pairs_zero_overlap": overlap_info["all_pairs_zero_overlap"],
                "pairwise_overlaps": overlap_info["pairwise_overlaps"],
            },
        },
    }

    # Validate top-level contract against API schema
    EvaluationResultResponse(**report)

    out_path = settings.REPORTS_DIR / "evaluation_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("\n=== FINAL CLEAN EVALUATION RESULTS (real_test evaluated ONCE) ===")
    print(f"git_commit={git_commit} | variant={settings.BINARY_MODEL_VARIANT} | T={settings.DEFAULT_ML_THRESHOLD} | seed=42")
    print(f"overlap_check_all_zero={overlap_info['all_pairs_zero_overlap']}")

    for ds_key in ("real_test", "synthetic_test_in_distribution"):
        ds = report["evaluated_datasets"][ds_key]
        print(f"\n--- Dataset: {ds_key} (n={ds['dataset_samples']}, LIME counts={ds['explanation_stats']}) ---")
        header = (
            f"{'Mode':<10} {'TP':>4} {'FP':>4} {'TN':>4} {'FN':>4} "
            f"{'Prec':>7} {'Rec':>7} {'F1':>7} {'FPR':>7} "
            f"{'NoLIME_Avg':>10} {'NoLIME_P95':>10} {'LIME_Avg':>9} {'LIME_P95':>9}"
        )
        print(header)
        print("-" * len(header))
        for mode in ("rule_only", "ml_only", "combined"):
            m = ds[mode]
            print(
                f"{mode:<10} "
                f"{m['true_positives']:>4} {m['false_positives']:>4} "
                f"{m['true_negatives']:>4} {m['false_negatives']:>4} "
                f"{m['precision']:>7.4f} {m['recall']:>7.4f} {m['f1']:>7.4f} {m['false_positive_rate']:>7.4f} "
                f"{m['avg_latency_without_lime_ms']:>10.2f} {m['p95_latency_without_lime_ms']:>10.2f} "
                f"{m['avg_latency_with_lime_ms']:>9.2f} {m['p95_latency_with_lime_ms']:>9.2f}"
            )
        print("Confusion matrices ([[TN, FP], [FN, TP]]):")
        for mode in ("rule_only", "ml_only", "combined"):
            print(f"  {mode}: {ds['confusion_matrix'][mode]}")

    print(f"\nSaved evaluation report to: {out_path}")
    return report


if __name__ == "__main__":
    run_final_evaluation()
