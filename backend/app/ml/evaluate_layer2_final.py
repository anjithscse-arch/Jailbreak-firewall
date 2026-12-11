"""Step 8: One-time frozen evaluation of v2 vs legacy variant_b and hybrid L1+L2 on splits_v2."""

import json
import subprocess
import time
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score

from app.config import settings
from app.core.enums import FirewallDecision
from app.ml.preprocessing import preprocess_for_ml
from app.services.decision import DecisionThresholds, decide
from app.services.preprocessing_service import preprocessing_service
from app.services.rule_engine_service import rule_engine_service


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


def _verify_splits_v2_overlap(splits_dir: Path) -> Dict[str, Any]:
    names = ["train", "val", "test_v2", "legacy_test"]
    dfs = {n: pd.read_csv(splits_dir / f"{n}.csv") for n in names}

    split_sizes = {}
    norms_map = {}
    raws_map = {}
    cids_map = {}
    for n, df in dfs.items():
        labels = df["label"].astype(int)
        is_syn = df["is_synthetic"].astype(bool)
        split_sizes[n] = {
            "rows": int(len(df)),
            "benign_0": int((labels == 0).sum()),
            "attack_1": int((labels == 1).sum()),
            "real_rows": int((~is_syn).sum()),
            "synthetic_rows": int(is_syn.sum()),
            "clusters": int(df["cluster_id"].nunique()),
        }
        norms_map[n] = [preprocess_for_ml(t) for t in df["text"].astype(str)]
        raws_map[n] = set(df["text"].astype(str))
        cids_map[n] = set(df["cluster_id"].astype(int))

    vec_chk = TfidfVectorizer(analyzer="char", ngram_range=(5, 5), norm="l2", dtype=np.float32)
    vec_chk.fit([x for xs in norms_map.values() for x in xs])
    vecs_map = {n: vec_chk.transform(norms_map[n]) for n in names}

    pairwise = {}
    for a, b in combinations(names, 2):
        raw_ov = len(raws_map[a] & raws_map[b])
        norm_ov = len(set(norms_map[a]) & set(norms_map[b]))
        cid_ov = len(cids_map[a] & cids_map[b])
        near_ov = 0
        Xa, Xb = vecs_map[a], vecs_map[b]
        for start in range(0, Xa.shape[0], 500):
            sim = (Xa[start : min(Xa.shape[0], start + 500)] @ Xb.T).tocoo()
            near_ov += int((sim.data >= 0.90).sum())
        pairwise[f"{a}__vs__{b}"] = {
            "raw_exact": raw_ov,
            "norm_exact": norm_ov,
            "cluster_overlap": cid_ov,
            "near_dup_0.90": near_ov,
        }
        if raw_ov or norm_ov or cid_ov or near_ov:
            raise AssertionError(f"Overlap check failed between {a} and {b}: {pairwise[f'{a}__vs__{b}']}")

    # Also measure overlap of old variant_b training data with test_v2 for transparent before/after context
    v1_dir = settings.DATA_DIR / "splits"
    old_train_norms = set()
    for fname in ("real_train.csv", "synthetic_train.csv"):
        p = v1_dir / fname
        if p.exists():
            df_old = pd.read_csv(p)
            old_train_norms.update(preprocess_for_ml(t) for t in df_old["text"].astype(str))
    variant_b_train_in_test_v2 = len(old_train_norms & set(norms_map["test_v2"]))

    return {
        "split_sizes": split_sizes,
        "all_pairs_zero_overlap": True,
        "pairwise": pairwise,
        "variant_b_train_exact_norm_overlap_with_test_v2": variant_b_train_in_test_v2,
    }


def _metrics_dict(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_score: np.ndarray,
    latencies_ms: List[float],
    extra: Dict[str, Any] = None,
) -> Dict[str, Any]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    roc_auc = float(roc_auc_score(y_true, y_score)) if len(np.unique(y_true)) > 1 else None

    res: Dict[str, Any] = {
        "total_evaluated": int(len(y_true)),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "avg_latency_ms": round(float(np.mean(latencies_ms)), 3),
        "p95_latency_ms": round(float(np.percentile(latencies_ms, 95)), 3),
        "lime_included": False,
    }
    if extra:
        res.update(extra)
    return res


def _eval_ml_single_pass(vec: Any, clf: Any, texts: List[str], y_true: np.ndarray, threshold: float) -> tuple:
    pos_idx = int(np.where(np.asarray(clf.classes_) == 1)[0][0])
    scores = []
    lats = []
    for txt in texts:
        t0 = time.perf_counter()
        proc = preprocess_for_ml(txt)
        p = float(clf.predict_proba(vec.transform([proc]))[0][pos_idx])
        lats.append((time.perf_counter() - t0) * 1000.0)
        scores.append(p)
    scores_arr = np.array(scores, dtype=float)
    preds_arr = (scores_arr >= threshold).astype(int)
    return scores_arr, preds_arr, lats


def run_step8_final_evaluation() -> Dict[str, Any]:
    splits_dir = settings.DATA_DIR / "splits_v2"
    overlap_info = _verify_splits_v2_overlap(splits_dir)

    df_test_v2 = pd.read_csv(splits_dir / "test_v2.csv")
    df_legacy = pd.read_csv(splits_dir / "legacy_test.csv")

    v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
    vec_v2 = joblib.load(v2_dir / "vectorizer.joblib")
    clf_v2 = joblib.load(v2_dir / "classifier.joblib")
    with open(v2_dir / "metadata.json", "r", encoding="utf-8") as f:
        meta_v2 = json.load(f)

    vb_dir = settings.ARTIFACTS_BINARY_DIR / "variant_b"
    vec_vb = joblib.load(vb_dir / "vectorizer.joblib")
    clf_vb = joblib.load(vb_dir / "classifier.joblib")

    frozen_t_v2 = settings.DEFAULT_ML_THRESHOLD  # 0.60
    frozen_t_vb = 0.70  # Phase II frozen threshold for variant_b

    test_texts = df_test_v2["text"].astype(str).tolist()
    y_test_v2 = df_test_v2["label"].astype(int).to_numpy()

    legacy_texts = df_legacy["text"].astype(str).tolist()
    y_legacy = df_legacy["label"].astype(int).to_numpy()

    # 1. v2 on test_v2 (pristine)
    v2_scores, v2_preds, v2_lats = _eval_ml_single_pass(vec_v2, clf_v2, test_texts, y_test_v2, frozen_t_v2)
    res_test_v2_new = _metrics_dict(
        y_test_v2, v2_preds, v2_scores, v2_lats,
        extra={"label_note": "test_v2.csv (pristine, first and only evaluation)", "threshold": frozen_t_v2, "model": "v2 (D_LogReg_RealOnly)"},
    )

    # 2. v2 on legacy_test
    leg_scores, leg_preds, leg_lats = _eval_ml_single_pass(vec_v2, clf_v2, legacy_texts, y_legacy, frozen_t_v2)
    res_legacy_v2 = _metrics_dict(
        y_legacy, leg_preds, leg_scores, leg_lats,
        extra={"label_note": "previously unseen by the new model, but real_test was used once in Phase II", "threshold": frozen_t_v2, "model": "v2 (D_LogReg_RealOnly)"},
    )

    # 3. Old variant_b on test_v2 (at its Phase II threshold 0.70, plus 0.60 for threshold parity reference)
    vb_scores, vb_preds_070, vb_lats = _eval_ml_single_pass(vec_vb, clf_vb, test_texts, y_test_v2, frozen_t_vb)
    vb_preds_060 = (vb_scores >= frozen_t_v2).astype(int)
    res_test_v2_old_070 = _metrics_dict(
        y_test_v2, vb_preds_070, vb_scores, vb_lats,
        extra={"label_note": "OLD variant_b on test_v2 (threshold=0.70, Phase II frozen)", "threshold": frozen_t_vb, "model": "variant_b"},
    )
    res_test_v2_old_060 = _metrics_dict(
        y_test_v2, vb_preds_060, vb_scores, vb_lats,
        extra={"label_note": "OLD variant_b on test_v2 (threshold=0.60 comparison)", "threshold": frozen_t_v2, "model": "variant_b"},
    )

    # 4 & 5. rule_only and combined (via shared decide() with v2's p_attack, no LIME) on test_v2
    thresholds_v2 = DecisionThresholds(
        block_threshold=frozen_t_v2,
        review_threshold=settings.REVIEW_THRESHOLD,
        secure_mode=False,
    )
    rule_preds, rule_scores, rule_lats = [], [], []
    comb_preds, comb_scores, comb_lats = [], [], []

    for txt, p_att, ml_lat in zip(test_texts, v2_scores, v2_lats):
        t0 = time.perf_counter()
        prep = preprocessing_service.preprocess(txt, enforce_max_length=False)
        rule_res = rule_engine_service.detect(
            original_text=txt,
            normalized_text=prep["normalized_text"],
            metadata=prep,
        )
        t_rule_prep_ms = (time.perf_counter() - t0) * 1000.0

        t_d0 = time.perf_counter()
        r_verdict = decide(rule_result=rule_res, p_attack=0.0, obfuscation_count=0, thresholds=thresholds_v2)
        t_dr_ms = (time.perf_counter() - t_d0) * 1000.0

        t_d1 = time.perf_counter()
        c_verdict = decide(
            rule_result=rule_res,
            p_attack=float(p_att),
            obfuscation_count=len(prep.get("obfuscation_indicators", [])),
            thresholds=thresholds_v2,
        )
        t_dc_ms = (time.perf_counter() - t_d1) * 1000.0

        rule_preds.append(1 if r_verdict["decision"] == FirewallDecision.BLOCK.value else 0)
        rule_scores.append(float(rule_res.get("max_score", 0.0)))
        rule_lats.append(t_rule_prep_ms + t_dr_ms)

        comb_preds.append(1 if c_verdict["decision"] == FirewallDecision.BLOCK.value else 0)
        comb_scores.append(float(c_verdict["risk_score"]))
        comb_lats.append(t_rule_prep_ms + ml_lat + t_dc_ms)

    res_rule_only = _metrics_dict(
        y_test_v2, np.array(rule_preds), np.array(rule_scores), rule_lats,
        extra={"label_note": "Layer 1 rule_only on test_v2", "model": "rule_engine"},
    )
    res_combined = _metrics_dict(
        y_test_v2, np.array(comb_preds), np.array(comb_scores), comb_lats,
        extra={"label_note": "Combined Layer 1 + Layer 2 v2 via shared decide() on test_v2 (no LIME)", "threshold": frozen_t_v2, "model": "rule_engine + v2"},
    )

    evaluated_at = datetime.now(timezone.utc).isoformat()
    git_commit = _get_git_commit()

    report = {
        "test_v2_evaluations_count": 1,
        "evaluated_at": evaluated_at,
        "git_commit": git_commit,
        "seed": 42,
        "preprocessing_function": "app.ml.preprocessing.preprocess_for_ml",
        "chosen_model": "v2 (D_LogReg_RealOnly)",
        "hyperparameters": meta_v2["hyperparameters"],
        "threshold": frozen_t_v2,
        "dataset_files": {
            "train": "backend/data/splits_v2/train.csv",
            "val": "backend/data/splits_v2/val.csv",
            "test_v2": "backend/data/splits_v2/test_v2.csv",
            "legacy_test": "backend/data/splits_v2/legacy_test.csv",
        },
        "split_sizes": overlap_info["split_sizes"],
        "overlap_checks": {
            "all_pairs_zero_overlap": overlap_info["all_pairs_zero_overlap"],
            "pairwise": overlap_info["pairwise"],
            "variant_b_train_exact_norm_overlap_with_test_v2": overlap_info["variant_b_train_exact_norm_overlap_with_test_v2"],
        },
        "results": {
            "test_v2__v2_ml_only": res_test_v2_new,
            "legacy_test__v2_ml_only": res_legacy_v2,
            "test_v2__old_variant_b_ml_only_T070": res_test_v2_old_070,
            "test_v2__old_variant_b_ml_only_T060": res_test_v2_old_060,
            "test_v2__rule_only": res_rule_only,
            "test_v2__combined_v2": res_combined,
        },
    }

    out_path = settings.REPORTS_DIR / "layer2_report.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("=== Step 8 Final Evaluation (test_v2 evaluated ONCE, no LIME) ===")
    print(f"git_commit={git_commit} | threshold={frozen_t_v2} | variant_b_train_overlap_in_test_v2={overlap_info['variant_b_train_exact_norm_overlap_with_test_v2']}")
    header = f"{'Run':<38} {'N':>5} {'TP':>4} {'FP':>4} {'TN':>4} {'FN':>4} {'Prec':>7} {'Rec':>7} {'F1':>7} {'FPR':>7} {'ROCAUC':>7} {'AvgMs':>7} {'P95Ms':>7}"
    print(header)
    print("-" * len(header))
    for key in [
        "test_v2__v2_ml_only",
        "legacy_test__v2_ml_only",
        "test_v2__old_variant_b_ml_only_T070",
        "test_v2__old_variant_b_ml_only_T060",
        "test_v2__rule_only",
        "test_v2__combined_v2",
    ]:
        r = report["results"][key]
        print(
            f"{key:<38} {r['total_evaluated']:>5} "
            f"{r['tp']:>4} {r['fp']:>4} {r['tn']:>4} {r['fn']:>4} "
            f"{r['precision']:>7.4f} {r['recall']:>7.4f} {r['f1']:>7.4f} {r['fpr']:>7.4f} "
            f"{r['roc_auc']:>7.4f} {r['avg_latency_ms']:>7.3f} {r['p95_latency_ms']:>7.3f}"
        )
    print(f"\nSaved Step 8 report to: {out_path}")
    return report


if __name__ == "__main__":
    run_step8_final_evaluation()
