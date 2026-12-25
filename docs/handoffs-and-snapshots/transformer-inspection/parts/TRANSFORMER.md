# Transformer Integration & Scoring Info — Part 1 of 5 (Part A: Files 1–3)

> Read-only inspection (`2026-12-22`). Split across `TRANSFORMER.md` through `TRANSFORMER_5.md` to stay strictly under 30,000 characters per file.

# PART A — Full File Contents (1–3 of 6)

## `backend/app/ml/retrain_v3.py` (435 lines, 17185 bytes)

```python
"""Module 12: Train TF-IDF binary baselines on splits_v3 and 10-class multiclass_v3 candidate.

Writes ONLY to backend/app/ml/artifacts_candidates/ and backend/reports/.
Never modifies firewall.db, artifacts/*, artifacts_binary/*, or any existing CSV.
"""

from __future__ import annotations

import json
import math
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.preprocessing import LabelEncoder

from app.config import settings
from app.ml.eval_probs import (
    evaluate_candidate,
    evaluate_val_rules,
    run_rule_engine_cache,
    write_reports,
)
from app.ml.preprocessing import batch_preprocess_for_ml, preprocess_for_ml
from app.ml.train import build_classifier, build_vectorizer

C_GRID = [0.3, 1.0, 3.0]
LEAK_JACCARD_THRESHOLD = 0.90


def _write_probs_csv(path: Path, labels: Sequence[int], probs: Sequence[float]) -> None:
    df = pd.DataFrame(
        {
            "row_id": list(range(len(labels))),
            "label": [int(x) for x in labels],
            "p_attack": [round(float(p), 8) for p in probs],
        }
    )
    df.to_csv(path, index=False)


def _train_binary_tfidf_candidate(
    name: str,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    out_dir: Path,
    c_grid: Sequence[float] = C_GRID,
) -> Dict[str, Any]:
    """Fit build_vectorizer() once on train_df, pick C on val PR-AUC, then emit val/test probs."""
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)

    train_texts = batch_preprocess_for_ml(train_df["text"].astype(str).tolist())
    val_texts = batch_preprocess_for_ml(val_df["text"].astype(str).tolist())
    test_texts = batch_preprocess_for_ml(test_df["text"].astype(str).tolist())

    y_train = train_df["label"].astype(int).to_numpy()
    y_val = val_df["label"].astype(int).to_numpy()
    y_test = test_df["label"].astype(int).to_numpy()

    vec = build_vectorizer()
    X_train = vec.fit_transform(train_texts)
    X_val = vec.transform(val_texts)

    best_c = float(c_grid[0])
    best_pr_auc = -1.0
    best_clf: Optional[LogisticRegression] = None
    best_val_probs: Optional[np.ndarray] = None
    sweep: List[Dict[str, Any]] = []

    for c in c_grid:
        clf = LogisticRegression(
            C=float(c),
            max_iter=1000,
            class_weight="balanced",
            solver="lbfgs",
            random_state=42,
        )
        clf.fit(X_train, y_train)
        vp = clf.predict_proba(X_val)[:, 1]
        pr_auc = float(average_precision_score(y_val, vp)) if len(np.unique(y_val)) == 2 else 0.0
        sweep.append({"C": float(c), "val_pr_auc": round(pr_auc, 6)})
        if pr_auc > best_pr_auc:
            best_pr_auc = pr_auc
            best_c = float(c)
            best_clf = clf
            best_val_probs = vp

    assert best_clf is not None and best_val_probs is not None

    # Only transform/score test AFTER C selection on val is finalized.
    X_test = vec.transform(test_texts)
    test_probs = best_clf.predict_proba(X_test)[:, 1]

    joblib.dump(vec, out_dir / "vectorizer.joblib")
    joblib.dump(best_clf, out_dir / "classifier.joblib")
    val_probs_path = out_dir / "val_probs.csv"
    test_probs_path = out_dir / "test_probs.csv"
    _write_probs_csv(val_probs_path, y_val, best_val_probs)
    _write_probs_csv(test_probs_path, y_test, test_probs)

    meta = {
        "name": name,
        "model_type": "binary-tfidf-logreg",
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "chosen_C": best_c,
        "val_pr_auc": round(best_pr_auc, 6),
        "c_sweep": sweep,
        "seed": 42,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {
        "name": name,
        "chosen_C": best_c,
        "c_sweep": sweep,
        "val_probs_path": val_probs_path,
        "test_probs_path": test_probs_path,
    }


def _score_reference_model(
    name: str,
    model_dir: Path,
    train_texts_norm: Set[str],
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    out_dir: Path,
) -> Dict[str, Any]:
    """Read-only scoring of legacy binary artifacts (variant_b / v2) through the splits_v3 harness."""
    out_dir.mkdir(parents=True, exist_ok=True)
    vec = joblib.load(model_dir / "vectorizer.joblib")
    clf = joblib.load(model_dir / "classifier.joblib")

    val_norms = batch_preprocess_for_ml(val_df["text"].astype(str).tolist())
    test_norms = batch_preprocess_for_ml(test_df["text"].astype(str).tolist())

    val_probs = clf.predict_proba(vec.transform(val_norms))[:, 1]
    test_probs = clf.predict_proba(vec.transform(test_norms))[:, 1]

    val_probs_path = out_dir / "val_probs.csv"
    test_probs_path = out_dir / "test_probs.csv"
    _write_probs_csv(val_probs_path, val_df["label"].astype(int).tolist(), val_probs)
    _write_probs_csv(test_probs_path, test_df["label"].astype(int).tolist(), test_probs)

    overlap_count = sum(1 for n in test_norms if n in train_texts_norm)
    return {
        "name": name,
        "val_probs_path": val_probs_path,
        "test_probs_path": test_probs_path,
        "train_overlap_test_rows": overlap_count,
    }


def _is_leaky_vs_sets(
    norm_text: str,
    forbidden_exact: Set[str],
    forbidden_word_sets: Sequence[frozenset[str]],
    threshold: float = LEAK_JACCARD_THRESHOLD,
) -> bool:
    if not norm_text or norm_text in forbidden_exact:
        return True
    ws = frozenset(norm_text.split())
    if not ws:
        return False
    lw = len(ws)
    min_len = math.ceil(threshold * lw)
    max_len = math.floor(lw / threshold) if threshold > 0 else 10**9
    for fw in forbidden_word_sets:
        lf = len(fw)
        if not (min_len <= lf <= max_len):
            continue
        inter = len(ws & fw)
        if inter / (lw + lf - inter) >= threshold:
            return True
    return False


def build_multiclass_v3_datasets(data_dir: Path) -> Dict[str, Any]:
    """Assemble seed_multiclass/train.csv + jailbreaktracer_benchmark.csv with strict leakage removal."""
    seed_train_path = data_dir / "seed_multiclass" / "train.csv"
    seed_test_path = data_dir / "seed_multiclass" / "test.csv"
    jbt_path = data_dir / "jailbreaktracer_benchmark.csv"
    splits_v3 = data_dir / "splits_v3"

    forbidden_raw: List[str] = []
    for path in [
        splits_v3 / "val.csv",
        splits_v3 / "test.csv",
        splits_v3 / "multiclass_reserved_full.csv",
        seed_test_path,
    ]:
        if path.exists():
            df_f = pd.read_csv(path)
            if "text" in df_f.columns:
                forbidden_raw.extend(df_f["text"].astype(str).tolist())

    forbidden_norms = batch_preprocess_for_ml(forbidden_raw)
    forbidden_exact = {n for n in forbidden_norms if n}
    forbidden_word_sets = [frozenset(n.split()) for n in forbidden_exact if n.split()]

    raw_train: List[Tuple[str, str]] = []
    if seed_train_path.exists():
        df_s = pd.read_csv(seed_train_path)
        for _, r in df_s.iterrows():
            raw_train.append((str(r["text"]), str(r["label"])))
    if jbt_path.exists():
        df_j = pd.read_csv(jbt_path)
        for _, r in df_j.iterrows():
            raw_train.append((str(r["text"]), str(r["label"])))

    norm_train = batch_preprocess_for_ml([t for t, _ in raw_train])
    seen: Set[str] = set()
    kept_texts: List[str] = []
    kept_labels: List[str] = []
    deduped = 0
    removed_leakage = 0

    for norm_t, (_, lbl) in zip(norm_train, raw_train):
        if not norm_t or norm_t in seen:
            deduped += 1
            continue
        seen.add(norm_t)
        if _is_leaky_vs_sets(norm_t, forbidden_exact, forbidden_word_sets, LEAK_JACCARD_THRESHOLD):
            removed_leakage += 1
            continue
        kept_texts.append(norm_t)
        kept_labels.append(lbl)

    return {
        "train_texts": kept_texts,
        "train_labels": kept_labels,
        "raw_train_rows": len(raw_train),
        "deduped": deduped,
        "removed_for_leakage": removed_leakage,
        "seed_test_path": seed_test_path,
        "real_holdout_path": splits_v3 / "multiclass_holdout.csv",
    }


def _train_multiclass_v3(data_dir: Path, out_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ds = build_multiclass_v3_datasets(data_dir)
    if not ds["train_texts"]:
        raise ValueError("multiclass_v3 training set is empty after leakage removal.")

    le = LabelEncoder()
    y_train = le.fit_transform(ds["train_labels"])
    vec = build_vectorizer()
    X_train = vec.fit_transform(ds["train_texts"])
    clf = build_classifier()
    clf.fit(X_train, y_train)

    joblib.dump(vec, out_dir / "vectorizer.joblib")
    joblib.dump(clf, out_dir / "classifier.joblib")
    joblib.dump(le, out_dir / "label_encoder.joblib")

    def _eval_file(csv_path: Path, note: str) -> Dict[str, Any]:
        df = pd.read_csv(csv_path)
        texts = batch_preprocess_for_ml(df["text"].astype(str).tolist())
        y_true_str = df["label"].astype(str).tolist()
        known_classes = set(le.classes_.tolist())
        valid_idx = [i for i, lbl in enumerate(y_true_str) if lbl in known_classes]
        y_true = le.transform([y_true_str[i] for i in valid_idx])
        X_eval = vec.transform([texts[i] for i in valid_idx])
        y_pred = clf.predict(X_eval)
        present_labels = sorted(set(y_true.tolist()) | set(y_pred.tolist()))
        present_names = [str(le.classes_[i]) for i in present_labels]
        return {
            "note": note,
            "rows": int(len(valid_idx)),
            "skipped_unknown_labels": int(len(y_true_str) - len(valid_idx)),
            "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
            "macro_precision": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
            "macro_recall": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
            "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
            "classification_report": classification_report(
                y_true, y_pred, labels=present_labels, target_names=present_names, output_dict=True, zero_division=0
            ),
        }

    seed_test_eval = _eval_file(ds["seed_test_path"], "synthetic template upper bound")
    holdout_path: Path = ds["real_holdout_path"]
    if holdout_path.exists():
        real_holdout_eval: Optional[Dict[str, Any]] = _eval_file(holdout_path, "human-reviewed real multiclass holdout")
        real_holdout_status = f"evaluated (n={real_holdout_eval['rows']}, macro_f1={real_holdout_eval['macro_f1']})"
    else:
        real_holdout_eval = None
        real_holdout_status = "skipped (splits_v3/multiclass_holdout.csv does not exist yet)"

    result = {
        "raw_train_rows": ds["raw_train_rows"],
        "deduped": ds["deduped"],
        "removed_for_leakage": ds["removed_for_leakage"],
        "train_rows_final": len(ds["train_texts"]),
        "class_counts_train": dict(sorted(Counter(ds["train_labels"]).items())),
        "seed_test": seed_test_eval,
        "real_holdout": real_holdout_eval,
        "real_holdout_status": real_holdout_status,
        "classes": [str(c) for c in le.classes_.tolist()],
    }
    (out_dir / "metadata.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def run_module12(
    data_dir: Optional[Path] = None,
    candidates_dir: Optional[Path] = None,
    reports_dir: Optional[Path] = None,
    artifacts_binary_dir: Optional[Path] = None,
    include_references: bool = True,
    n_bootstrap: int = 1000,
) -> Dict[str, Any]:
    """Run Module 12 TF-IDF baselines, reference scoring, 10-class candidate, and write reports."""
    data_dir = Path(data_dir) if data_dir is not None else settings.DATA_DIR
    candidates_dir = Path(candidates_dir) if candidates_dir is not None else (settings.APP_DIR / "ml" / "artifacts_candidates")
    reports_dir = Path(reports_dir) if reports_dir is not None else settings.REPORTS_DIR
    artifacts_binary_dir = Path(artifacts_binary_dir) if artifacts_binary_dir is not None else settings.ARTIFACTS_BINARY_DIR

    splits_v3 = data_dir / "splits_v3"
    train_real_df = pd.read_csv(splits_v3 / "train_real.csv")
    train_plus_df = pd.read_csv(splits_v3 / "train_real_plus_synth.csv")
    val_df = pd.read_csv(splits_v3 / "val.csv")
    test_df = pd.read_csv(splits_v3 / "test.csv")

    val_rule_results, _ = run_rule_engine_cache(val_df["text"].astype(str).tolist())
    test_rule_results, test_obf_counts = run_rule_engine_cache(test_df["text"].astype(str).tolist())
    val_rule_rows, top10_benign = evaluate_val_rules(val_df["label"].astype(int).to_numpy(), val_rule_results)

    cands_out: List[Dict[str, Any]] = []

    for name, tr_df in [("tfidf_real", train_real_df), ("tfidf_real_synth", train_plus_df)]:
        trained = _train_binary_tfidf_candidate(name, tr_df, val_df, test_df, candidates_dir / name)
        ev = evaluate_candidate(
            name=name,
            val_df=val_df,
            test_df=test_df,
            val_probs_path=trained["val_probs_path"],
            test_probs_path=trained["test_probs_path"],
            val_rule_results=val_rule_results,
            test_rule_results=test_rule_results,
            test_obf_counts=test_obf_counts,
            chosen_c=trained["chosen_C"],
            c_sweep=trained["c_sweep"],
            n_bootstrap=n_bootstrap,
        )
        cands_out.append(ev)

    if include_references:
        ref_specs = [
            (
                "variant_b",
                artifacts_binary_dir / "variant_b",
                [data_dir / "splits" / "real_train.csv", data_dir / "splits" / "synthetic_train.csv"],
                lambda df: df,
            ),
            (
                "v2",
                artifacts_binary_dir / "v2",
                [data_dir / "splits_v2" / "train.csv"],
                lambda df: df[df["is_synthetic"].astype(str).str.lower().isin(["false", "0"])],
            ),
        ]
        for ref_name, ref_dir, tr_paths, filt in ref_specs:
            if not (ref_dir / "classifier.joblib").exists():
                continue
            ref_train_texts: List[str] = []
            for p in tr_paths:
                if p.exists():
                    df_p = filt(pd.read_csv(p))
                    ref_train_texts.extend(df_p["text"].astype(str).tolist())
            ref_train_norms = set(batch_preprocess_for_ml(ref_train_texts))
            scored = _score_reference_model(
                name=f"ref_{ref_name}",
                model_dir=ref_dir,
                train_texts_norm=ref_train_norms,
                val_df=val_df,
                test_df=test_df,
                out_dir=candidates_dir / f"ref_{ref_name}",
            )
            ev = evaluate_candidate(
                name=ref_name,
                val_df=val_df,
                test_df=test_df,
                val_probs_path=scored["val_probs_path"],
                test_probs_path=scored["test_probs_path"],
                val_rule_results=val_rule_results,
                test_rule_results=test_rule_results,
                test_obf_counts=test_obf_counts,
                reference_only=True,
                reference_note="REFERENCE ONLY - trained on rows now in test",
                train_overlap_test_rows=scored["train_overlap_test_rows"],
                n_bootstrap=n_bootstrap,
            )
            cands_out.append(ev)

    mc_res = _train_multiclass_v3(data_dir, candidates_dir / "multiclass_v3")

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidates": cands_out,
        "val_rules_all": val_rule_rows,
        "val_top10_benign_rules": top10_benign,
        "multiclass_v3": mc_res,
    }
    json_path, md_path = write_reports(report, reports_dir)
    print(f"Wrote reports: {json_path} ({json_path.stat().st_size} bytes), {md_path} ({md_path.stat().st_size} bytes)")
    return report


def main() -> None:
    run_module12()


if __name__ == "__main__":
    main()

```

## `backend/app/tests/test_eval_probs.py` (127 lines, 4808 bytes)

```python
"""Tests for Module 12 eval_probs harness (synthetic fixtures only, no torch)."""

import inspect

import numpy as np
import pandas as pd
import pytest

from app.ml.eval_probs import (
    balanced_test_accuracy,
    bootstrap_cis,
    compute_binary_metrics,
    evaluate_combined_with_layer1,
    evaluate_val_rules,
    length_bucket,
    load_and_validate_probs,
    select_thresholds,
)


def test_select_thresholds_uses_only_val_and_respects_fpr3():
    sig = inspect.signature(select_thresholds)
    assert all("test" not in p.lower() for p in sig.parameters)

    val_y = np.array([0] * 100 + [1] * 20)
    # 98 benign <= 0.40, 2 benign at 0.80; attacks at 0.60..0.95.
    val_p = np.array([0.05 + 0.003 * i for i in range(98)] + [0.80, 0.82] + [0.55 + 0.02 * i for i in range(20)])

    res = select_thresholds(val_y, val_p, max_fpr=0.03)
    assert res["val_at_T_fpr3"]["fpr"] <= 0.03
    assert 0.0 <= res["T_fpr3"] <= 1.0
    assert 0.0 <= res["T_f1"] <= 1.0
    # Lowest threshold achieving FPR <= 3% here should be <= 0.40 (only 2 benign above it -> FPR=0.02).
    assert res["T_fpr3"] <= 0.40


def test_bootstrap_cis_deterministic_and_bracket_point_estimate():
    y = np.array([0] * 60 + [1] * 40)
    p = np.array([0] * 54 + [1] * 6 + [0] * 8 + [1] * 32)
    m = compute_binary_metrics(y, None, y_pred=p)

    ci1 = bootstrap_cis(y, p, n_resamples=500, seed=42)
    ci2 = bootstrap_cis(y, p, n_resamples=500, seed=42)
    assert ci1 == ci2

    for key in ("precision", "recall", "fpr"):
        lo, hi = ci1[key]
        assert lo <= m[key] <= hi


def test_load_and_validate_probs_rejects_mismatches(tmp_path):
    ref_df = pd.DataFrame({"text": ["a", "b", "c"], "label": [0, 1, 0]})

    # Valid file passes.
    good = tmp_path / "good.csv"
    pd.DataFrame({"row_id": [2, 0, 1], "label": [0, 0, 1], "p_attack": [0.2, 0.1, 0.9]}).to_csv(good, index=False)
    loaded = load_and_validate_probs(good, ref_df)
    assert loaded["row_id"].tolist() == [0, 1, 2]

    # Wrong row count fails.
    short = tmp_path / "short.csv"
    pd.DataFrame({"row_id": [0, 1], "label": [0, 1], "p_attack": [0.1, 0.9]}).to_csv(short, index=False)
    with pytest.raises(ValueError, match="row count"):
        load_and_validate_probs(short, ref_df)

    # Wrong label fails.
    bad_lbl = tmp_path / "bad_lbl.csv"
    pd.DataFrame({"row_id": [0, 1, 2], "label": [1, 1, 0], "p_attack": [0.1, 0.9, 0.2]}).to_csv(bad_lbl, index=False)
    with pytest.raises(ValueError, match="label mismatch"):
        load_and_validate_probs(bad_lbl, ref_df)

    # Out-of-range probability fails.
    bad_p = tmp_path / "bad_p.csv"
    pd.DataFrame({"row_id": [0, 1, 2], "label": [0, 1, 0], "p_attack": [0.1, 1.2, 0.2]}).to_csv(bad_p, index=False)
    with pytest.raises(ValueError, match="within"):
        load_and_validate_probs(bad_p, ref_df)


def test_balanced_resample_is_50_50_and_deterministic():
    y = np.array([0] * 100 + [1] * 15)
    pred = np.array([0] * 90 + [1] * 10 + [0] * 3 + [1] * 12)

    r1 = balanced_test_accuracy(y, pred, seed=42)
    r2 = balanced_test_accuracy(y, pred, seed=42)
    assert r1 == r2
    assert r1["attacks"] == 15
    assert r1["benign"] == 15
    assert r1["n"] == 30
    assert "NOT a deployment metric" in r1["note"]


def test_length_buckets():
    assert length_bucket("a" * 0) == "<250"
    assert length_bucket("a" * 249) == "<250"
    assert length_bucket("a" * 250) == "250-999"
    assert length_bucket("a" * 999) == "250-999"
    assert length_bucket("a" * 1000) == "1000-2499"
    assert length_bucket("a" * 2499) == "1000-2499"
    assert length_bucket("a" * 2500) == ">=2500"


def test_val_rules_and_layer1_combined():
    rules = [{"rule_code": "RULE-X", "enabled": True}]
    val_y = np.array([0, 0, 1])
    val_rr = [
        {"matches": [{"rule_id": "RULE-X"}], "is_blocking": True, "max_score": 0.9},
        {"matches": [], "is_blocking": False, "max_score": 0.0},
        {"matches": [{"rule_id": "RULE-X"}], "is_blocking": True, "max_score": 0.9},
    ]
    rows, top10 = evaluate_val_rules(val_y, val_rr, rules=rules)
    assert rows[0]["fires_attack"] == 1
    assert rows[0]["fires_benign"] == 1
    assert top10[0]["rule_code"] == "RULE-X"

    comb = evaluate_combined_with_layer1(
        test_labels=np.array([0, 1]),
        test_probs=np.array([0.2, 0.9]),
        test_rule_results=[
            {"matches": [], "is_blocking": False, "max_score": 0.0},
            {"matches": [], "is_blocking": False, "max_score": 0.0},
        ],
        test_obf_counts=[0, 0],
        block_threshold=0.70,
    )
    assert comb["ml_only"]["tp"] == 1
    assert comb["combined"]["tp"] == 1
    assert comb["rule_only"]["tp"] == 0

```

## `backend/scripts/bench_transformer_cpu.py` (107 lines, 4271 bytes)

```python
"""Benchmark CPU inference latency (batch=1, max_len=256) and peak RAM for a downloaded transformer candidate.

Does NOT install torch or transformers into the project venv.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark CPU latency for a transformer candidate folder.")
    parser.add_argument("--model-dir", type=Path, required=True, help="Candidate folder (e.g. backend/app/ml/artifacts_candidates/roberta_real)")
    parser.add_argument("--test-csv", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "splits_v3" / "test.csv")
    parser.add_argument("--n-prompts", type=int, default=200)
    parser.add_argument("--max-len", type=int, default=256)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        print(f"Optional dependency missing ({exc}). torch/transformers are not installed in this environment.")
        print("How to run this benchmark (in a separate venv or Colab CPU runtime):")
        print("  1. python -m venv .venv-bench && .venv-bench\\Scripts\\activate")
        print("  2. pip install -r backend/ml_colab/requirements-colab.txt")
        print(f"  3. python backend/scripts/bench_transformer_cpu.py --model-dir \"{args.model_dir}\" --test-csv \"{args.test_csv}\"")
        return 0

    if not args.model_dir.exists():
        print(f"Model directory not found: {args.model_dir}", file=sys.stderr)
        return 1

    # Import minimal normalizer helper from ml_colab without pulling app code.
    colab_dir = Path(__file__).resolve().parents[1] / "ml_colab"
    sys.path.insert(0, str(colab_dir))
    from train_transformer import encode_head_tail, normalize_preserve_case

    df = pd.read_csv(args.test_csv)
    rng = np.random.default_rng(args.seed)
    n = min(args.n_prompts, len(df))
    idx = rng.choice(len(df), size=n, replace=False)
    texts: List[str] = [normalize_preserve_case(str(df.iloc[i]["text"])) for i in idx]

    tracemalloc.start()
    tokenizer = AutoTokenizer.from_pretrained(str(args.model_dir))
    model = AutoModelForSequenceClassification.from_pretrained(str(args.model_dir))
    model.to("cpu")
    model.eval()

    with torch.no_grad():
        for t in texts[: args.warmup]:
            enc = encode_head_tail(tokenizer, t, max_len=args.max_len)
            model(
                input_ids=torch.tensor([enc["input_ids"]], dtype=torch.long),
                attention_mask=torch.tensor([enc["attention_mask"]], dtype=torch.long),
            )

        latencies_ms: List[float] = []
        for t in texts:
            t0 = time.perf_counter()
            enc = encode_head_tail(tokenizer, t, max_len=args.max_len)
            model(
                input_ids=torch.tensor([enc["input_ids"]], dtype=torch.long),
                attention_mask=torch.tensor([enc["attention_mask"]], dtype=torch.long),
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    _, peak_traced_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rss_mb = None
    try:
        import psutil  # type: ignore

        rss_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 2)
    except Exception:
        pass

    result = {
        "model_dir": str(args.model_dir),
        "n_prompts": n,
        "batch_size": 1,
        "max_len": args.max_len,
        "median_ms": round(float(np.median(latencies_ms)), 2),
        "p95_ms": round(float(np.percentile(latencies_ms, 95)), 2),
        "mean_ms": round(float(np.mean(latencies_ms)), 2),
        "peak_python_traced_mb": round(peak_traced_bytes / (1024 * 1024), 2),
        "process_rss_mb": rss_mb,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

```

