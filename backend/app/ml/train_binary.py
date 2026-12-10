"""Train binary Layer 2 decision classifiers (Variant A: real_train only, Variant B: real_train + synthetic_train)."""

import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import FeatureUnion

from app.config import settings
from app.ml.preprocessing import batch_preprocess_for_ml

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

RANDOM_STATE = 42


def _get_git_commit() -> str:
    """Return current git HEAD commit hash, or 'unknown' if unavailable."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(settings.BASE_DIR.parent),
            stderr=subprocess.DEVNULL,
        )
        return out.decode("utf-8").strip()
    except Exception:
        return "unknown"


def _build_vectorizer() -> FeatureUnion:
    """Build hybrid word 1-2 gram and character 3-5 gram TF-IDF FeatureUnion."""
    word_vectorizer = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        min_df=1,
        max_features=12000,
        sublinear_tf=True,
    )
    char_vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=2,
        max_features=15000,
        sublinear_tf=True,
    )
    return FeatureUnion([
        ("word", word_vectorizer),
        ("char", char_vectorizer),
    ])


def _train_and_eval_variant(
    variant_name: str,
    train_df: pd.DataFrame,
    data_files: List[str],
    val_df: pd.DataFrame,
    out_dir: Path,
    git_commit: str,
) -> Dict[str, Any]:
    """Fit binary TF-IDF + LogisticRegression variant and evaluate strictly on real_val."""
    t0 = time.perf_counter()
    train_texts = batch_preprocess_for_ml(train_df["text"].astype(str).tolist())
    y_train = train_df["label"].astype(int).to_numpy()

    val_texts = batch_preprocess_for_ml(val_df["text"].astype(str).tolist())
    y_val = val_df["label"].astype(int).to_numpy()

    vectorizer = _build_vectorizer()
    X_train = vectorizer.fit_transform(train_texts)
    X_val = vectorizer.transform(val_texts)

    classifier = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=RANDOM_STATE,
    )
    classifier.fit(X_train, y_train)
    train_seconds = time.perf_counter() - t0

    classes = classifier.classes_.tolist()
    pos_idx = int(np.where(classifier.classes_ == 1)[0][0])
    val_probs = classifier.predict_proba(X_val)[:, pos_idx]
    y_val_pred = (val_probs >= 0.50).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_val, y_val_pred, labels=[0, 1]).ravel()
    precision = float(precision_score(y_val, y_val_pred, zero_division=0))
    recall = float(recall_score(y_val, y_val_pred, zero_division=0))
    f1 = float(f1_score(y_val, y_val_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    roc_auc = float(roc_auc_score(y_val, val_probs))

    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(vectorizer, out_dir / "vectorizer.joblib")
    joblib.dump(classifier, out_dir / "classifier.joblib")

    n_features = X_train.shape[1]
    metadata: Dict[str, Any] = {
        "variant": variant_name,
        "model_type": "binary-tfidf-logreg",
        "git_commit": git_commit,
        "data_files": data_files,
        "validation_file": "real_val.csv",
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "train_label_counts": {
            "0": int((y_train == 0).sum()),
            "1": int((y_train == 1).sum()),
        },
        "val_label_counts": {
            "0": int((y_val == 0).sum()),
            "1": int((y_val == 1).sum()),
        },
        "n_features": int(n_features),
        "classes": classes,
        "seed": RANDOM_STATE,
        "hyperparameters": {
            "word_ngram_range": [1, 2],
            "char_ngram_range": [3, 5],
            "classifier": "LogisticRegression",
            "class_weight": "balanced",
            "max_iter": 1000,
            "random_state": RANDOM_STATE,
        },
        "train_time_sec": round(train_seconds, 3),
        "validation_metrics_at_0_5": {
            "tp": int(tp),
            "fp": int(fp),
            "tn": int(tn),
            "fn": int(fn),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "roc_auc": round(roc_auc, 4),
            "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    with open(out_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    return metadata


def train_all_variants() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Train Variant A (real_train) and Variant B (real_train + synthetic_train) and compare on real_val."""
    splits_dir = settings.DATA_DIR / "splits"
    artifacts_binary_dir = settings.APP_DIR / "ml" / "artifacts_binary"

    real_train = pd.read_csv(splits_dir / "real_train.csv")
    synth_train = pd.read_csv(splits_dir / "synthetic_train.csv")
    real_val = pd.read_csv(splits_dir / "real_val.csv")

    git_commit = _get_git_commit()

    meta_a = _train_and_eval_variant(
        variant_name="variant_a",
        train_df=real_train,
        data_files=["real_train.csv"],
        val_df=real_val,
        out_dir=artifacts_binary_dir / "variant_a",
        git_commit=git_commit,
    )

    combined_train = pd.concat([real_train, synth_train], ignore_index=True)
    meta_b = _train_and_eval_variant(
        variant_name="variant_b",
        train_df=combined_train,
        data_files=["real_train.csv", "synthetic_train.csv"],
        val_df=real_val,
        out_dir=artifacts_binary_dir / "variant_b",
        git_commit=git_commit,
    )

    print("\n=== Binary Model Validation Comparison (evaluated ONLY on real_val.csv, threshold=0.50) ===")
    header = f"{'Variant':<12} {'TrainRows':>9} {'TP':>5} {'FP':>5} {'TN':>5} {'FN':>5} {'Prec':>8} {'Recall':>8} {'F1':>8} {'FPR':>8} {'ROC-AUC':>8}"
    print(header)
    print("-" * len(header))
    for meta in (meta_a, meta_b):
        m = meta["validation_metrics_at_0_5"]
        print(
            f"{meta['variant']:<12} "
            f"{meta['train_rows']:>9} "
            f"{m['tp']:>5} "
            f"{m['fp']:>5} "
            f"{m['tn']:>5} "
            f"{m['fn']:>5} "
            f"{m['precision']:>8.4f} "
            f"{m['recall']:>8.4f} "
            f"{m['f1']:>8.4f} "
            f"{m['fpr']:>8.4f} "
            f"{m['roc_auc']:>8.4f}"
        )
    print("\nConfusion Matrices (rows=BENIGN(0),ATTACK(1); cols=BENIGN(0),ATTACK(1)):")
    for meta in (meta_a, meta_b):
        print(f"  {meta['variant']}: {meta['validation_metrics_at_0_5']['confusion_matrix']}")

    return meta_a, meta_b


if __name__ == "__main__":
    train_all_variants()
