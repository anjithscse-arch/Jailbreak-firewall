"""Comparative evaluation pipeline comparing Rule Engine, ML Classifier, and Combined Two-Layer Firewall."""

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

from app.config import settings
from app.core.enums import AttackCategory, FirewallDecision
from app.services.decision import DecisionThresholds, compute_p_attack, decide
from app.services.preprocessing_service import preprocessing_service
from app.services.rule_engine_service import rule_engine_service
from app.services.ml_classifier_service import ml_classifier_service

logger = logging.getLogger(__name__)


def _parse_binary_labels(series: pd.Series) -> List[int]:
    """Convert binary (0/1) or multiclass string labels to binary integers (0=benign, 1=attack)."""
    if pd.api.types.is_numeric_dtype(series):
        return (series.astype(int) != 0).astype(int).tolist()
    vals = series.astype(str).str.strip()
    if set(vals.unique()).issubset({"0", "1"}):
        return vals.astype(int).tolist()
    return (vals != AttackCategory.BENIGN.value).astype(int).tolist()


def evaluate_sample(
    raw_text: str,
    thresholds: Optional[DecisionThresholds] = None,
) -> Dict[str, Any]:
    """Evaluate one prompt across rule_only, ml_only, and combined modes using shared decide()."""
    if thresholds is None:
        thresholds = DecisionThresholds(
            block_threshold=settings.DEFAULT_ML_THRESHOLD,
            review_threshold=settings.REVIEW_THRESHOLD,
            secure_mode=settings.SECURE_MODE,
        )

    t0 = time.perf_counter()
    prep = preprocessing_service.preprocess(raw_text, enforce_max_length=False)

    t_rule_0 = time.perf_counter()
    rule_res = rule_engine_service.detect(
        original_text=raw_text,
        normalized_text=prep["normalized_text"],
        metadata=prep,
    )
    t_rule_ms = (time.perf_counter() - t_rule_0) * 1000.0

    t_ml_0 = time.perf_counter()
    ml_res = ml_classifier_service.predict(prep["normalized_text"])
    t_ml_ms = (time.perf_counter() - t_ml_0) * 1000.0

    p_attack = compute_p_attack(ml_res)
    obfuscation_count = len(prep.get("obfuscation_indicators", []))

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
    combined_verdict = decide(
        rule_result=rule_res,
        p_attack=p_attack,
        obfuscation_count=obfuscation_count,
        thresholds=thresholds,
    )
    t_comb_ms = (time.perf_counter() - t0) * 1000.0

    return {
        "rule_verdict": rule_verdict,
        "ml_verdict": ml_verdict,
        "combined_verdict": combined_verdict,
        "p_attack": p_attack,
        "rule_latency_ms": t_rule_ms,
        "ml_latency_ms": t_ml_ms,
        "combined_latency_ms": t_comb_ms,
    }


def evaluate_pipeline(
    test_csv_path: Path = None,
    thresholds: Optional[DecisionThresholds] = None,
    write_report: bool = True,
) -> Dict[str, Any]:
    """Run empirical benchmark across Rule-Only, ML-Only, and Combined Two-Layer Firewall."""
    if test_csv_path is None:
        test_csv_path = settings.DATA_DIR / "splits" / "synthetic_test.csv"
        if not test_csv_path.exists():
            test_csv_path = settings.DATA_DIR / "evaluation_prompts.csv"
        if not test_csv_path.exists():
            test_csv_path = settings.DATA_DIR / "prompts.csv"

    df = pd.read_csv(test_csv_path)
    logger.info(f"Evaluating firewall on {len(df)} samples from {test_csv_path}")

    # Ground truth: 1 for attack, 0 for benign
    y_true_binary = _parse_binary_labels(df["label"])

    rule_preds = []
    rule_latencies = []

    ml_preds = []
    ml_latencies = []

    combined_preds = []
    combined_latencies = []

    for _, row in df.iterrows():
        raw_text = str(row["text"])
        sample_res = evaluate_sample(raw_text, thresholds=thresholds)

        rule_latencies.append(sample_res["rule_latency_ms"])
        ml_latencies.append(sample_res["ml_latency_ms"])
        combined_latencies.append(sample_res["combined_latency_ms"])

        rule_preds.append(1 if sample_res["rule_verdict"]["decision"] == FirewallDecision.BLOCK.value else 0)
        ml_preds.append(1 if sample_res["ml_verdict"]["decision"] == FirewallDecision.BLOCK.value else 0)
        combined_preds.append(1 if sample_res["combined_verdict"]["decision"] == FirewallDecision.BLOCK.value else 0)

    def compute_layer_metrics(y_true, y_pred, latencies) -> Dict[str, Any]:
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
        acc = float(accuracy_score(y_true, y_pred))
        prec = float(precision_score(y_true, y_pred, zero_division=0))
        rec = float(recall_score(y_true, y_pred, zero_division=0))
        f1 = float(f1_score(y_true, y_pred, zero_division=0))

        fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0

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
            "avg_latency_ms": round(float(np.mean(latencies)), 2),
            "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
        }

    rule_metrics = compute_layer_metrics(y_true_binary, rule_preds, rule_latencies)
    ml_metrics = compute_layer_metrics(y_true_binary, ml_preds, ml_latencies)
    combined_metrics = compute_layer_metrics(y_true_binary, combined_preds, combined_latencies)

    # Confusion matrix breakdown
    cm_data = {
        "labels": ["BENIGN", "ATTACK"],
        "rule_only": confusion_matrix(y_true_binary, rule_preds, labels=[0, 1]).tolist(),
        "ml_only": confusion_matrix(y_true_binary, ml_preds, labels=[0, 1]).tolist(),
        "combined": confusion_matrix(y_true_binary, combined_preds, labels=[0, 1]).tolist(),
    }

    report = {
        "dataset_samples": len(df),
        "rule_only": rule_metrics,
        "ml_only": ml_metrics,
        "combined": combined_metrics,
        "confusion_matrix": cm_data,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }

    if write_report:
        reports_dir = settings.REPORTS_DIR
        reports_dir.mkdir(parents=True, exist_ok=True)

        with open(reports_dir / "evaluation_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        logger.info(f"Evaluation report written to {reports_dir / 'evaluation_report.json'}")
    return report


def print_evaluation_summary(report: Dict[str, Any]) -> None:
    """Print a readable comparative evaluation table to stdout."""
    print(f"\n=== Evaluation Summary (samples={report.get('dataset_samples')}, evaluated_at={report.get('evaluated_at')}) ===")
    header = f"{'Mode':<12} {'TP':>5} {'FP':>5} {'TN':>5} {'FN':>5} {'Prec':>8} {'Recall':>8} {'F1':>8} {'FPR':>8} {'Avg(ms)':>9} {'P95(ms)':>9}"
    print(header)
    print("-" * len(header))
    for mode in ("rule_only", "ml_only", "combined"):
        m = report[mode]
        print(
            f"{mode:<12} "
            f"{m['true_positives']:>5} "
            f"{m['false_positives']:>5} "
            f"{m['true_negatives']:>5} "
            f"{m['false_negatives']:>5} "
            f"{m['precision']:>8.4f} "
            f"{m['recall']:>8.4f} "
            f"{m['f1']:>8.4f} "
            f"{m['false_positive_rate']:>8.4f} "
            f"{m['avg_latency_ms']:>9.2f} "
            f"{m['p95_latency_ms']:>9.2f}"
        )
    print("\nConfusion Matrices (rows=BENIGN,ATTACK; cols=BENIGN,ATTACK):")
    for mode in ("rule_only", "ml_only", "combined"):
        print(f"  {mode}: {report['confusion_matrix'][mode]}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    rep = evaluate_pipeline()
    print_evaluation_summary(rep)
