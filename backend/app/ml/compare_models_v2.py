"""Compare Layer 2 binary classifier candidates (A-E) on splits_v2/train.csv and splits_v2/val.csv."""

import json
import logging
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from app.config import settings
from app.ml.preprocessing import batch_preprocess_for_ml, preprocess_for_ml

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

RANDOM_STATE = 42


def _make_features(char_ngram_range: Tuple[int, int] = (3, 5)) -> FeatureUnion:
    return FeatureUnion([
        (
            "word",
            TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 2),
                min_df=1,
                max_features=12000,
                sublinear_tf=True,
            ),
        ),
        (
            "char",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=char_ngram_range,
                min_df=2,
                max_features=15000,
                sublinear_tf=True,
            ),
        ),
    ])


def _pos_probs(clf: Any, X) -> np.ndarray:
    probas = clf.predict_proba(X)
    classes = np.asarray(clf.classes_)
    pos_idx = int(np.where(classes == 1)[0][0])
    return probas[:, pos_idx]


def _measure_single_latency_ms(vec: Any, clf: Any, raw_texts: List[str], n_samples: int = 300) -> float:
    sample = raw_texts[: min(n_samples, len(raw_texts))]
    classes = np.asarray(clf.classes_)
    pos_idx = int(np.where(classes == 1)[0][0])
    lats = []
    for txt in sample:
        t0 = time.perf_counter()
        proc = preprocess_for_ml(txt)
        X = vec.transform([proc])
        _ = float(clf.predict_proba(X)[0][pos_idx])
        lats.append((time.perf_counter() - t0) * 1000.0)
    return float(np.mean(lats))


def _eval_candidate(
    name: str,
    description: str,
    vec: FeatureUnion,
    clf: Any,
    train_texts_proc: List[str],
    y_train: np.ndarray,
    val_raw_texts: List[str],
    val_texts_proc: List[str],
    y_val: np.ndarray,
    tmp_dir: Path,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    X_tr = vec.fit_transform(train_texts_proc)
    clf.fit(X_tr, y_train)
    train_time_s = time.perf_counter() - t0

    X_va = vec.transform(val_texts_proc)
    p_val = _pos_probs(clf, X_va)
    y_pred = (p_val >= 0.50).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_val, y_pred, labels=[0, 1]).ravel()
    prec = float(precision_score(y_val, y_pred, zero_division=0))
    rec = float(recall_score(y_val, y_pred, zero_division=0))
    f1 = float(f1_score(y_val, y_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    roc_auc = float(roc_auc_score(y_val, p_val))
    pr_auc = float(average_precision_score(y_val, p_val))

    lat_ms = _measure_single_latency_ms(vec, clf, val_raw_texts, n_samples=300)

    c_dir = tmp_dir / name
    c_dir.mkdir(parents=True, exist_ok=True)
    vec_p = c_dir / "vectorizer.joblib"
    clf_p = c_dir / "classifier.joblib"
    joblib.dump(vec, vec_p)
    joblib.dump(clf, clf_p)
    size_mb = (vec_p.stat().st_size + clf_p.stat().st_size) / (1024.0 * 1024.0)

    return {
        "name": name,
        "description": description,
        "train_rows": int(len(y_train)),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "train_time_s": round(train_time_s, 3),
        "latency_ms": round(lat_ms, 3),
        "model_size_mb": round(size_mb, 3),
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
    }


def run_comparison() -> Dict[str, Any]:
    splits_v2 = settings.DATA_DIR / "splits_v2"
    df_train = pd.read_csv(splits_v2 / "train.csv")
    df_val = pd.read_csv(splits_v2 / "val.csv")

    train_raw = df_train["text"].astype(str).tolist()
    train_proc = batch_preprocess_for_ml(train_raw)
    y_train = df_train["label"].astype(int).to_numpy()
    train_groups = df_train["cluster_id"].to_numpy()

    real_mask = ~df_train["is_synthetic"].astype(bool)
    real_train_proc = [t for t, keep in zip(train_proc, real_mask) if keep]
    y_train_real = y_train[real_mask.to_numpy()]

    val_raw = df_val["text"].astype(str).tolist()
    val_proc = batch_preprocess_for_ml(val_raw)
    y_val = df_val["label"].astype(int).to_numpy()

    # Step 4E: 5-fold GroupKFold CV on train.csv ONLY
    gkf = GroupKFold(n_splits=5)
    cv_rows: List[Dict[str, Any]] = []
    C_grid = [0.5, 1.0, 3.0, 10.0]
    char_grid = [(2, 4), (3, 5)]

    print("=== Step 4E: 5-Fold GroupKFold CV on train.csv (metric: average_precision) ===", flush=True)
    fold_indices = list(gkf.split(train_proc, y_train, groups=train_groups))
    for char_rng in char_grid:
        ap_by_c: Dict[float, List[float]] = {c: [] for c in C_grid}
        time_by_c: Dict[float, float] = {c: 0.0 for c in C_grid}
        t_vec_fold_total = 0.0
        for fold_num, (tr_idx, va_idx) in enumerate(fold_indices):
            t_vf0 = time.perf_counter()
            vec_fold = _make_features(char_ngram_range=char_rng)
            X_fold_tr = vec_fold.fit_transform([train_proc[i] for i in tr_idx])
            X_fold_va = vec_fold.transform([train_proc[i] for i in va_idx])
            t_vec_fold_total += time.perf_counter() - t_vf0

            for C_val in C_grid:
                t_c0 = time.perf_counter()
                clf_fold = LogisticRegression(
                    C=C_val,
                    class_weight="balanced",
                    max_iter=1000,
                    random_state=RANDOM_STATE,
                )
                clf_fold.fit(X_fold_tr, y_train[tr_idx])
                p_fold = clf_fold.predict_proba(X_fold_va)[:, 1]
                ap_by_c[C_val].append(float(average_precision_score(y_train[va_idx], p_fold)))
                time_by_c[C_val] += time.perf_counter() - t_c0

        for C_val in C_grid:
            fold_aps = ap_by_c[C_val]
            cv_rows.append({
                "char_ngram": str(char_rng),
                "C": C_val,
                "mean_ap": round(float(np.mean(fold_aps)), 4),
                "std_ap": round(float(np.std(fold_aps)), 4),
                "cv_time_s": round(t_vec_fold_total + time_by_c[C_val], 2),
            })
            print(
                f"  char={str(char_rng):<7} C={C_val:<4} -> mean_AP={cv_rows[-1]['mean_ap']:.4f} "
                f"(std={cv_rows[-1]['std_ap']:.4f}, {cv_rows[-1]['cv_time_s']}s)",
                flush=True,
            )

    best_cv = max(cv_rows, key=lambda r: r["mean_ap"])
    best_char = tuple(int(x) for x in best_cv["char_ngram"].strip("()").split(","))
    best_C = float(best_cv["C"])
    print(f"Best CV config: char_ngram={best_char}, C={best_C} (mean_AP={best_cv['mean_ap']:.4f})\n", flush=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        results: List[Dict[str, Any]] = []

        # A) Baseline
        results.append(
            _eval_candidate(
                name="A_LogReg_Baseline",
                description="Word(1-2)+Char(3-5) TF-IDF + LogReg(balanced, C=1.0) on full train",
                vec=_make_features((3, 5)),
                clf=LogisticRegression(class_weight="balanced", max_iter=1000, random_state=RANDOM_STATE),
                train_texts_proc=train_proc,
                y_train=y_train,
                val_raw_texts=val_raw,
                val_texts_proc=val_proc,
                y_val=y_val,
                tmp_dir=tmp_dir,
            )
        )

        # B) Calibrated LinearSVC (respecting GroupKFold on train clusters)
        gkf_splits = list(gkf.split(train_proc, y_train, groups=train_groups))
        results.append(
            _eval_candidate(
                name="B_Calibrated_LinearSVC",
                description="Word(1-2)+Char(3-5) TF-IDF + CalibratedClassifierCV(LinearSVC balanced, GroupKFold=5)",
                vec=_make_features((3, 5)),
                clf=CalibratedClassifierCV(
                    estimator=LinearSVC(class_weight="balanced", max_iter=2000, random_state=RANDOM_STATE),
                    cv=gkf_splits,
                    method="sigmoid",
                ),
                train_texts_proc=train_proc,
                y_train=y_train,
                val_raw_texts=val_raw,
                val_texts_proc=val_proc,
                y_val=y_val,
                tmp_dir=tmp_dir,
            )
        )

        # C) ComplementNB (designed for imbalanced text datasets; compared vs logistic models)
        results.append(
            _eval_candidate(
                name="C_ComplementNB",
                description="Word(1-2)+Char(3-5) TF-IDF + ComplementNB(alpha=1.0) on full train",
                vec=_make_features((3, 5)),
                clf=ComplementNB(alpha=1.0),
                train_texts_proc=train_proc,
                y_train=y_train,
                val_raw_texts=val_raw,
                val_texts_proc=val_proc,
                y_val=y_val,
                tmp_dir=tmp_dir,
            )
        )

        # D) Baseline with synthetic rows removed (real-only train)
        results.append(
            _eval_candidate(
                name="D_LogReg_RealOnly",
                description="Word(1-2)+Char(3-5) TF-IDF + LogReg(balanced, C=1.0) on real-only train",
                vec=_make_features((3, 5)),
                clf=LogisticRegression(class_weight="balanced", max_iter=1000, random_state=RANDOM_STATE),
                train_texts_proc=real_train_proc,
                y_train=y_train_real,
                val_raw_texts=val_raw,
                val_texts_proc=val_proc,
                y_val=y_val,
                tmp_dir=tmp_dir,
            )
        )

        # E) Best hyperparameter config from GroupKFold CV
        results.append(
            _eval_candidate(
                name="E_LogReg_TunedCV",
                description=f"Word(1-2)+Char{best_char} TF-IDF + LogReg(balanced, C={best_C}) on full train",
                vec=_make_features(best_char),
                clf=LogisticRegression(C=best_C, class_weight="balanced", max_iter=1000, random_state=RANDOM_STATE),
                train_texts_proc=train_proc,
                y_train=y_train,
                val_raw_texts=val_raw,
                val_texts_proc=val_proc,
                y_val=y_val,
                tmp_dir=tmp_dir,
            )
        )

    print("=== Step 4 Validation Comparison on val.csv (n=2124, default cutoff 0.50) ===")
    header = (
        f"{'Candidate':<24} {'TrRows':>6} {'TP':>4} {'FP':>4} {'TN':>4} {'FN':>4} "
        f"{'Prec':>7} {'Rec':>7} {'F1':>7} {'FPR':>7} {'ROCAUC':>7} {'PRAUC':>7} "
        f"{'TrainS':>7} {'Lat(ms)':>8} {'SizeMB':>7}"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['name']:<24} {r['train_rows']:>6} "
            f"{r['tp']:>4} {r['fp']:>4} {r['tn']:>4} {r['fn']:>4} "
            f"{r['precision']:>7.4f} {r['recall']:>7.4f} {r['f1']:>7.4f} {r['fpr']:>7.4f} "
            f"{r['roc_auc']:>7.4f} {r['pr_auc']:>7.4f} "
            f"{r['train_time_s']:>7.3f} {r['latency_ms']:>8.3f} {r['model_size_mb']:>7.3f}"
        )

    eligible = [r for r in results if r["fpr"] <= 0.05]
    if eligible:
        winner = max(eligible, key=lambda r: (r["f1"], r["pr_auc"]))
        rule_used = "Best validation F1 subject to FPR <= 5% (at default threshold 0.50)"
    else:
        min_fpr = min(r["fpr"] for r in results)
        winner = max([r for r in results if r["fpr"] == min_fpr], key=lambda r: (r["recall"], r["f1"]))
        rule_used = "No candidate satisfied FPR <= 5%; selected best recall at lowest FPR"

    print(f"\nSelection Rule: {rule_used}")
    print(f"Winner: {winner['name']} ({winner['description']})")
    print(f"  Metrics: Prec={winner['precision']:.4f}, Rec={winner['recall']:.4f}, F1={winner['f1']:.4f}, FPR={winner['fpr']:.4f}, ROC-AUC={winner['roc_auc']:.4f}, PR-AUC={winner['pr_auc']:.4f}")

    return {"cv_table": cv_rows, "best_cv": best_cv, "candidates": results, "winner": winner, "selection_rule": rule_used}


if __name__ == "__main__":
    run_comparison()
