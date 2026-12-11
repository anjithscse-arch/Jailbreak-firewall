"""Train the winning Layer 2 v2 binary model (Candidate D: real-only train, Word 1-2 + Char 3-5 TF-IDF + balanced LogReg)."""

import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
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
from sklearn.pipeline import FeatureUnion

from app.config import settings
from app.ml.preprocessing import batch_preprocess_for_ml

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

RANDOM_STATE = 42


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


def train_v2_model(save_dir: Path = None) -> Dict[str, Any]:
    """Fit Candidate D (LogReg balanced on real-only splits_v2/train.csv) and save artifacts."""
    splits_v2 = settings.DATA_DIR / "splits_v2"
    df_train_all = pd.read_csv(splits_v2 / "train.csv")
    df_train = df_train_all[~df_train_all["is_synthetic"].astype(bool)].copy().reset_index(drop=True)
    df_val = pd.read_csv(splits_v2 / "val.csv")

    t0 = time.perf_counter()
    train_texts = batch_preprocess_for_ml(df_train["text"].astype(str).tolist())
    y_train = df_train["label"].astype(int).to_numpy()

    val_texts = batch_preprocess_for_ml(df_val["text"].astype(str).tolist())
    y_val = df_val["label"].astype(int).to_numpy()

    vectorizer = FeatureUnion([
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
                ngram_range=(3, 5),
                min_df=2,
                max_features=15000,
                sublinear_tf=True,
            ),
        ),
    ])

    X_train = vectorizer.fit_transform(train_texts)
    classifier = LogisticRegression(
        C=1.0,
        class_weight="balanced",
        max_iter=1000,
        random_state=RANDOM_STATE,
    )
    classifier.fit(X_train, y_train)
    train_s = time.perf_counter() - t0

    pos_idx = int(np.where(classifier.classes_ == 1)[0][0])
    p_val = classifier.predict_proba(vectorizer.transform(val_texts))[:, pos_idx]
    y_val_pred = (p_val >= 0.50).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_val, y_val_pred, labels=[0, 1]).ravel()
    metadata: Dict[str, Any] = {
        "variant": "v2",
        "candidate_name": "D_LogReg_RealOnly",
        "model_type": "binary-tfidf-logreg",
        "preprocessing": "app.ml.preprocessing.preprocess_for_ml (NFKC, zero-width/control strip, Cyrillic/Greek HOMOGLYPH_MAP, whitespace collapse, lowercase; no global leetspeak)",
        "git_commit": _get_git_commit(),
        "data_files": ["splits_v2/train.csv (is_synthetic=False real rows only)"],
        "validation_file": "splits_v2/val.csv",
        "train_rows_total_in_csv": int(len(df_train_all)),
        "train_rows_used": int(len(df_train)),
        "train_label_counts": {"0": int((y_train == 0).sum()), "1": int((y_train == 1).sum())},
        "val_rows": int(len(df_val)),
        "val_label_counts": {"0": int((y_val == 0).sum()), "1": int((y_val == 1).sum())},
        "n_features": int(X_train.shape[1]),
        "classes": classifier.classes_.tolist(),
        "seed": RANDOM_STATE,
        "hyperparameters": {
            "word_ngram_range": [1, 2],
            "word_max_features": 12000,
            "char_ngram_range": [3, 5],
            "char_max_features": 15000,
            "classifier": "LogisticRegression",
            "C": 1.0,
            "class_weight": "balanced",
            "max_iter": 1000,
            "random_state": RANDOM_STATE,
        },
        "train_time_sec": round(train_s, 3),
        "validation_metrics_at_0_5": {
            "tp": int(tp),
            "fp": int(fp),
            "tn": int(tn),
            "fn": int(fn),
            "precision": round(float(precision_score(y_val, y_val_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_val, y_val_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_val, y_val_pred, zero_division=0)), 4),
            "fpr": round(float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0, 4),
            "roc_auc": round(float(roc_auc_score(y_val, p_val)), 4),
            "pr_auc": round(float(average_precision_score(y_val, p_val)), 4),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    out_dir = save_dir or (settings.ARTIFACTS_BINARY_DIR / "v2")
    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(vectorizer, out_dir / "vectorizer.joblib")
    joblib.dump(classifier, out_dir / "classifier.joblib")
    with open(out_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"Saved v2 artifacts to {out_dir} in {train_s:.2f}s")
    return metadata


if __name__ == "__main__":
    meta = train_v2_model()
    print(json.dumps(meta["validation_metrics_at_0_5"], indent=2))
