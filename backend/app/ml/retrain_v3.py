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
