"""Step 5: Validation-only threshold sweep and 10-bin probability calibration for v2 model."""

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, confusion_matrix, f1_score, precision_score, recall_score

from app.config import settings
from app.ml.preprocessing import batch_preprocess_for_ml
from app.ml.train_v2 import train_v2_model


def run_threshold_and_calibration() -> dict:
    v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
    if not ((v2_dir / "vectorizer.joblib").exists() and (v2_dir / "classifier.joblib").exists()):
        train_v2_model(v2_dir)

    vec = joblib.load(v2_dir / "vectorizer.joblib")
    clf = joblib.load(v2_dir / "classifier.joblib")
    pos_idx = int(np.where(clf.classes_ == 1)[0][0])

    df_val = pd.read_csv(settings.DATA_DIR / "splits_v2" / "val.csv")
    val_proc = batch_preprocess_for_ml(df_val["text"].astype(str).tolist())
    y_val = df_val["label"].astype(int).to_numpy()
    p_val = clf.predict_proba(vec.transform(val_proc))[:, pos_idx]

    thresholds = [round(0.30 + 0.05 * i, 2) for i in range(14)]
    sweep_rows = []
    for T in thresholds:
        y_pred = (p_val >= T).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_val, y_pred, labels=[0, 1]).ravel()
        prec = float(precision_score(y_val, y_pred, zero_division=0))
        rec = float(recall_score(y_val, y_pred, zero_division=0))
        f1 = float(f1_score(y_val, y_pred, zero_division=0))
        fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        sweep_rows.append({
            "T": T, "TP": int(tp), "FP": int(fp), "TN": int(tn), "FN": int(fn),
            "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "fpr": round(fpr, 4),
        })

    print(f"=== Step 5: Threshold Sweep on splits_v2/val.csv (n={len(df_val)}, Candidate D v2) ===")
    header = f"{'T':>5} {'TP':>5} {'FP':>5} {'TN':>5} {'FN':>5} {'Prec':>8} {'Recall':>8} {'F1':>8} {'FPR':>8}"
    print(header)
    print("-" * len(header))
    for r in sweep_rows:
        print(
            f"{r['T']:>5.2f} {r['TP']:>5} {r['FP']:>5} {r['TN']:>5} {r['FN']:>5} "
            f"{r['precision']:>8.4f} {r['recall']:>8.4f} {r['f1']:>8.4f} {r['fpr']:>8.4f}"
        )

    out_csv = settings.REPORTS_DIR / "v2_threshold_sweep.csv"
    pd.DataFrame(sweep_rows).to_csv(out_csv, index=False)

    # Selection rule: Best validation F1 subject to FPR <= 5%
    eligible = [r for r in sweep_rows if r["fpr"] <= 0.05]
    best_f1_row = max(eligible, key=lambda r: (r["f1"], r["recall"]))
    lowest_t_row = eligible[0]
    print(f"\nBest F1 subject to FPR <= 5%: T = {best_f1_row['T']:.2f} "
          f"(Prec={best_f1_row['precision']:.4f}, Rec={best_f1_row['recall']:.4f}, F1={best_f1_row['f1']:.4f}, FPR={best_f1_row['fpr']:.4f})")
    print(f"Lowest T with FPR <= 5%:      T = {lowest_t_row['T']:.2f} "
          f"(Prec={lowest_t_row['precision']:.4f}, Rec={lowest_t_row['recall']:.4f}, F1={lowest_t_row['f1']:.4f}, FPR={lowest_t_row['fpr']:.4f})")

    # 10-bin probability calibration table + Brier score
    brier = float(brier_score_loss(y_val, p_val))
    bins = np.linspace(0.0, 1.0, 11)
    print(f"\n=== 10-Bin Reliability Table on splits_v2/val.csv (Brier Score = {brier:.4f}) ===")
    cal_header = f"{'Bin':<12} {'Count':>6} {'MeanPredP':>11} {'ObsAttackRate':>14}"
    print(cal_header)
    print("-" * len(cal_header))
    cal_rows = []
    for i in range(10):
        lo, hi = bins[i], bins[i + 1]
        if i == 9:
            mask = (p_val >= lo) & (p_val <= hi)
        else:
            mask = (p_val >= lo) & (p_val < hi)
        cnt = int(mask.sum())
        mean_p = float(p_val[mask].mean()) if cnt > 0 else float("nan")
        obs_rate = float(y_val[mask].mean()) if cnt > 0 else float("nan")
        bin_lbl = f"[{lo:.1f}, {hi:.1f}{']' if i == 9 else ')'}"
        mean_str = f"{mean_p:>11.4f}" if cnt > 0 else f"{'N/A':>11}"
        obs_str = f"{obs_rate:>14.4f}" if cnt > 0 else f"{'N/A':>14}"
        print(f"{bin_lbl:<12} {cnt:>6} {mean_str} {obs_str}")
        cal_rows.append({"bin": bin_lbl, "count": cnt, "mean_pred_p": None if cnt == 0 else round(mean_p, 4), "obs_attack_rate": None if cnt == 0 else round(obs_rate, 4)})

    return {"sweep": sweep_rows, "best_f1_row": best_f1_row, "lowest_t_row": lowest_t_row, "brier_score": round(brier, 4), "calibration": cal_rows}


if __name__ == "__main__":
    run_threshold_and_calibration()
