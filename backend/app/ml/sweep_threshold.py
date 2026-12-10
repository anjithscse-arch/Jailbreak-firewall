"""Validation-only block threshold sweep using real_val.csv."""

import logging
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from app.config import settings
from app.core.enums import FirewallDecision
from app.services.decision import DecisionThresholds, compute_p_attack, decide
from app.services.ml_classifier_service import ml_classifier_service
from app.services.preprocessing_service import preprocessing_service
from app.services.rule_engine_service import rule_engine_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def run_threshold_sweep(max_fpr: float = 0.05) -> Dict[str, Any]:
    """Sweep block threshold from 0.30 to 0.95 (step 0.05) on real_val ONLY."""
    val_path = settings.DATA_DIR / "splits" / "real_val.csv"
    df_val = pd.read_csv(val_path)
    y_true = df_val["label"].astype(int).to_numpy()

    # Run Layer 1 + Layer 2 once per validation sample (without LIME overhead since decision ignores LIME)
    cached_samples = []
    for _, row in df_val.iterrows():
        raw_text = str(row["text"])
        prep = preprocessing_service.preprocess(raw_text, enforce_max_length=False)
        rule_res = rule_engine_service.detect(
            original_text=raw_text,
            normalized_text=prep["normalized_text"],
            metadata=prep,
        )
        ml_res = ml_classifier_service.predict(prep["normalized_text"], include_explanation=False)
        p_attack = compute_p_attack(ml_res)
        obf_count = len(prep.get("obfuscation_indicators", []))
        cached_samples.append((rule_res, p_attack, obf_count))

    thresholds = [round(0.30 + 0.05 * i, 2) for i in range(14)]  # 0.30 .. 0.95
    rows: List[Dict[str, Any]] = []

    for T in thresholds:
        thresh = DecisionThresholds(
            block_threshold=T,
            review_threshold=settings.REVIEW_THRESHOLD,
            secure_mode=False,
        )
        y_pred = []
        y_pred_ml_only = []
        for rule_res, p_attack, obf_count in cached_samples:
            verdict = decide(
                rule_result=rule_res,
                p_attack=p_attack,
                obfuscation_count=obf_count,
                thresholds=thresh,
            )
            y_pred.append(1 if verdict["decision"] == FirewallDecision.BLOCK.value else 0)
            y_pred_ml_only.append(1 if p_attack >= T else 0)

        y_pred_arr = np.array(y_pred, dtype=int)
        y_ml_arr = np.array(y_pred_ml_only, dtype=int)
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred_arr, labels=[0, 1]).ravel()
        ml_tn, ml_fp, _, _ = confusion_matrix(y_true, y_ml_arr, labels=[0, 1]).ravel()
        prec = float(precision_score(y_true, y_pred_arr, zero_division=0))
        rec = float(recall_score(y_true, y_pred_arr, zero_division=0))
        f1 = float(f1_score(y_true, y_pred_arr, zero_division=0))
        fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        ml_fpr = float(ml_fp / (ml_fp + ml_tn)) if (ml_fp + ml_tn) > 0 else 0.0

        rows.append(
            {
                "T": T,
                "TP": int(tp),
                "FP": int(fp),
                "TN": int(tn),
                "FN": int(fn),
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "fpr": round(fpr, 4),
                "ml_only_fpr": round(ml_fpr, 4),
            }
        )

    sweep_df = pd.DataFrame(rows)
    out_csv = settings.REPORTS_DIR / "threshold_sweep.csv"
    sweep_df.to_csv(out_csv, index=False)

    eligible_combined = [r for r in rows if r["fpr"] <= max_fpr]
    eligible_ml = [r for r in rows if r["ml_only_fpr"] <= max_fpr]
    chosen = eligible_combined[0] if eligible_combined else (eligible_ml[0] if eligible_ml else None)

    print(f"\n=== Threshold Sweep on real_val.csv (n={len(df_val)}, binary_variant={settings.BINARY_MODEL_VARIANT}) ===")
    header = f"{'T':>5} {'TP':>5} {'FP':>5} {'TN':>5} {'FN':>5} {'Prec':>8} {'Recall':>8} {'F1':>8} {'FPR':>8} {'ML_FPR':>8}"
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['T']:>5.2f} "
            f"{r['TP']:>5} "
            f"{r['FP']:>5} "
            f"{r['TN']:>5} "
            f"{r['FN']:>5} "
            f"{r['precision']:>8.4f} "
            f"{r['recall']:>8.4f} "
            f"{r['f1']:>8.4f} "
            f"{r['fpr']:>8.4f} "
            f"{r['ml_only_fpr']:>8.4f}"
        )

    print(f"\nSaved sweep table to: {out_csv}")
    if eligible_combined:
        c = eligible_combined[0]
        print(f"Selected lowest T with combined FPR <= {max_fpr:.2%}: T = {c['T']:.2f}")
    elif eligible_ml:
        c = eligible_ml[0]
        print(
            f"NOTE: No threshold achieved combined FPR <= {max_fpr:.2%} (Layer 1 rule_only alone has FPR floor = 25/273 = 0.0916 on real_val)."
        )
        print(
            f"Selected lowest T keeping Layer 2 (ml_only) FPR <= {max_fpr:.2%}: "
            f"T = {c['T']:.2f} (ml_only_fpr={c['ml_only_fpr']:.4f}, combined_fpr={c['fpr']:.4f}, F1={c['f1']:.4f}, Precision={c['precision']:.4f}, Recall={c['recall']:.4f})"
        )
    else:
        print(f"WARNING: No threshold achieved FPR <= {max_fpr:.2%}")

    return {"rows": rows, "selected": chosen, "csv_path": str(out_csv)}


if __name__ == "__main__":
    run_threshold_sweep(max_fpr=0.05)
