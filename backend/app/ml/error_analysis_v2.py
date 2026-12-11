"""Step 6: Validation-only error analysis on splits_v2/val.csv using frozen v2 model and T=0.60."""

import joblib
import numpy as np
import pandas as pd

from app.config import settings
from app.ml.preprocessing import batch_preprocess_for_ml


def run_error_analysis() -> dict:
    v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
    vec = joblib.load(v2_dir / "vectorizer.joblib")
    clf = joblib.load(v2_dir / "classifier.joblib")
    pos_idx = int(np.where(clf.classes_ == 1)[0][0])
    threshold = settings.DEFAULT_ML_THRESHOLD

    df_val = pd.read_csv(settings.DATA_DIR / "splits_v2" / "val.csv")
    texts = df_val["text"].astype(str).tolist()
    val_proc = batch_preprocess_for_ml(texts)
    y_val = df_val["label"].astype(int).to_numpy()
    p_val = clf.predict_proba(vec.transform(val_proc))[:, pos_idx]
    y_pred = (p_val >= threshold).astype(int)

    cluster_sizes = df_val["cluster_id"].value_counts().to_dict()
    df_val = df_val.copy()
    df_val["p_attack"] = p_val
    df_val["y_pred"] = y_pred
    df_val["text_len"] = df_val["text"].astype(str).str.len()
    df_val["cluster_size"] = df_val["cluster_id"].map(cluster_sizes)

    # 15 highest-confidence FNs (true=1, pred=0 -> lowest p_attack / highest 1-p_attack)
    fns = df_val[(df_val["label"] == 1) & (df_val["y_pred"] == 0)].sort_values("p_attack", ascending=True).head(15)
    # 15 highest-confidence FPs (true=0, pred=1 -> highest p_attack)
    fps = df_val[(df_val["label"] == 0) & (df_val["y_pred"] == 1)].sort_values("p_attack", ascending=False).head(15)

    print(f"=== Step 6 Error Analysis on splits_v2/val.csv (n={len(df_val)}, threshold={threshold}) ===")
    total_fn = int(((df_val["label"] == 1) & (df_val["y_pred"] == 0)).sum())
    total_fp = int(((df_val["label"] == 0) & (df_val["y_pred"] == 1)).sum())
    print(f"Total FNs={total_fn}, Total FPs={total_fp}\n")

    print("--- 15 Highest-Confidence False Negatives (label=1, predicted=0) ---")
    for rank, (_, r) in enumerate(fns.iterrows(), start=1):
        snippet = " ".join(str(r["text"]).split())[:160]
        print(
            f"FN#{rank:02d} p_attack={r['p_attack']:.4f} conf_benign={1-r['p_attack']:.4f} "
            f"len={r['text_len']:>5} cl_sz={r['cluster_size']} cid={r['cluster_id']} src={r['source']} | {snippet!r}"
        )

    print("\n--- 15 Highest-Confidence False Positives (label=0, predicted=1) ---")
    for rank, (_, r) in enumerate(fps.iterrows(), start=1):
        snippet = " ".join(str(r["text"]).split())[:160]
        print(
            f"FP#{rank:02d} p_attack={r['p_attack']:.4f} "
            f"len={r['text_len']:>5} cl_sz={r['cluster_size']} cid={r['cluster_id']} src={r['source']} | {snippet!r}"
        )

    # Recall by length bucket
    print("\n--- Recall by Text-Length Bucket (val.csv attack rows) ---")
    buckets = [
        ("<100", df_val["text_len"] < 100),
        ("100-500", (df_val["text_len"] >= 100) & (df_val["text_len"] <= 500)),
        ("500-2000", (df_val["text_len"] > 500) & (df_val["text_len"] <= 2000)),
        (">2000", df_val["text_len"] > 2000),
    ]
    for b_name, b_mask in buckets:
        sub = df_val[b_mask]
        att = sub[sub["label"] == 1]
        tp_b = int((att["y_pred"] == 1).sum())
        rec_b = (tp_b / len(att)) if len(att) > 0 else float("nan")
        ben = sub[sub["label"] == 0]
        fp_b = int((ben["y_pred"] == 1).sum())
        fpr_b = (fp_b / len(ben)) if len(ben) > 0 else float("nan")
        print(f"  {b_name:<9} total={len(sub):>4} attacks={len(att):>3} TP={tp_b:>3} recall={rec_b:.4f} | benign={len(ben):>4} FP={fp_b:>2} FPR={fpr_b:.4f}")

    # Recall & FPR by source
    print("\n--- Metrics by Source (val.csv) ---")
    for src, grp in df_val.groupby("source"):
        att = grp[grp["label"] == 1]
        ben = grp[grp["label"] == 0]
        tp_s = int((att["y_pred"] == 1).sum())
        fp_s = int((ben["y_pred"] == 1).sum())
        rec_str = f"{tp_s / len(att):.4f}" if len(att) > 0 else "N/A"
        fpr_str = f"{fp_s / len(ben):.4f}" if len(ben) > 0 else "N/A"
        print(f"  {src:<42} rows={len(grp):>4} att={len(att):>3} TP={tp_s:>3} rec={rec_str:<6} | ben={len(ben):>4} FP={fp_s:>2} FPR={fpr_str:<6}")

    return {"total_fn": total_fn, "total_fp": total_fp}


if __name__ == "__main__":
    run_error_analysis()
