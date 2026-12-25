# PART 3c — `backend/app/ml/eval_probs.py` (Full Contents)

## `backend/app/ml/eval_probs.py` (598 lines, 23675 bytes)

```python
"""Model-agnostic probability evaluation harness for splits_v3 binary candidates.

Thresholds are selected strictly on validation data (never test).
Layer 1 combination uses the real rule engine (DEFAULT_RULES, read-only) and app.services.decision.decide().
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from app.config import settings
from app.rule_engine.default_rules import DEFAULT_RULES, rule_can_block_alone
from app.rule_engine.matcher import RuleMatcher
from app.rule_engine.scorer import RuleScorer
from app.services.decision import DecisionThresholds, decide
from app.services.preprocessing_service import preprocessing_service

MAX_REPORT_BYTES = 1_000_000
LENGTH_BUCKETS = ["<250", "250-999", "1000-2499", ">=2500"]


def length_bucket(text: str) -> str:
    """Map raw text character length to Module 12 evaluation bucket."""
    n = len("" if text is None else str(text))
    if n < 250:
        return "<250"
    if n < 1000:
        return "250-999"
    if n < 2500:
        return "1000-2499"
    return ">=2500"


def load_and_validate_probs(probs_path: Path, ref_df: pd.DataFrame) -> pd.DataFrame:
    """Load row_id,label,p_attack CSV and verify exact row-count, ID, and label alignment with ref_df."""
    df = pd.read_csv(probs_path)
    required = {"row_id", "label", "p_attack"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{probs_path}: missing required columns: {sorted(missing)}")
    if len(df) != len(ref_df):
        raise ValueError(f"{probs_path}: row count mismatch (got {len(df)}, expected {len(ref_df)})")

    df = df.copy()
    df["row_id"] = df["row_id"].astype(int)
    df["label"] = df["label"].astype(int)
    df["p_attack"] = df["p_attack"].astype(float)

    if df["row_id"].duplicated().any():
        raise ValueError(f"{probs_path}: duplicate row_id values detected")
    expected_ids = set(range(len(ref_df)))
    got_ids = set(df["row_id"].tolist())
    if got_ids != expected_ids:
        raise ValueError(f"{probs_path}: row_id set must equal 0..{len(ref_df)-1}")

    df = df.sort_values("row_id").reset_index(drop=True)
    ref_labels = ref_df["label"].astype(int).to_numpy()
    got_labels = df["label"].to_numpy()
    if not np.array_equal(ref_labels, got_labels):
        mismatches = int(np.sum(ref_labels != got_labels))
        raise ValueError(f"{probs_path}: label mismatch on {mismatches} row(s) vs reference CSV")

    probs = df["p_attack"].to_numpy()
    if not np.all(np.isfinite(probs)) or np.any((probs < 0.0) | (probs > 1.0)):
        raise ValueError(f"{probs_path}: p_attack must be finite and within [0.0, 1.0]")
    return df


def _safe_div(num: float, den: float) -> Optional[float]:
    return float(num / den) if den > 0 else None


def compute_binary_metrics(
    y_true: np.ndarray,
    p_attack: Optional[np.ndarray],
    threshold: Optional[float] = None,
    y_pred: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Compute confusion counts and standard binary metrics (plus ROC/PR-AUC when probabilities given)."""
    yt = np.asarray(y_true, dtype=int)
    if y_pred is None:
        if p_attack is None or threshold is None:
            raise ValueError("Provide either y_pred or both p_attack and threshold.")
        yp = (np.asarray(p_attack, dtype=float) >= float(threshold)).astype(int)
    else:
        yp = np.asarray(y_pred, dtype=int)

    tp = int(np.sum((yt == 1) & (yp == 1)))
    fp = int(np.sum((yt == 0) & (yp == 1)))
    tn = int(np.sum((yt == 0) & (yp == 0)))
    fn = int(np.sum((yt == 1) & (yp == 0)))

    prec = _safe_div(tp, tp + fp)
    rec = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * tp, 2 * tp + fp + fn)
    fpr = _safe_div(fp, fp + tn)
    acc = _safe_div(tp + tn, len(yt))

    roc_auc: Optional[float] = None
    pr_auc: Optional[float] = None
    if p_attack is not None and len(np.unique(yt)) == 2:
        pa = np.asarray(p_attack, dtype=float)
        roc_auc = float(roc_auc_score(yt, pa))
        pr_auc = float(average_precision_score(yt, pa))

    def _r(v: Optional[float]) -> Optional[float]:
        return round(v, 4) if v is not None else None

    return {
        "n": int(len(yt)),
        "attacks": int(np.sum(yt == 1)),
        "benign": int(np.sum(yt == 0)),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": _r(prec),
        "recall": _r(rec),
        "f1": _r(f1),
        "fpr": _r(fpr),
        "accuracy": _r(acc),
        "roc_auc": _r(roc_auc),
        "pr_auc": _r(pr_auc),
    }


def select_thresholds(
    val_labels: np.ndarray,
    val_probs: np.ndarray,
    max_fpr: float = 0.03,
) -> Dict[str, Any]:
    """Select headline T_fpr3 and secondary T_f1 using VALIDATION data only (no test input)."""
    yt = np.asarray(val_labels, dtype=int)
    vp = np.asarray(val_probs, dtype=float)
    if len(yt) != len(vp) or len(yt) == 0:
        raise ValueError("val_labels and val_probs must be non-empty and equal length.")

    unique_probs = sorted({float(x) for x in np.unique(vp)})
    candidates = sorted(set([0.0] + unique_probs + [1.0, float(np.max(vp)) + 1e-6]))

    t_fpr3: Optional[float] = None
    best_f1 = -1.0
    t_f1 = 1.0

    for t in candidates:
        yp = (vp >= t).astype(int)
        tp = int(np.sum((yt == 1) & (yp == 1)))
        fp = int(np.sum((yt == 0) & (yp == 1)))
        tn = int(np.sum((yt == 0) & (yp == 0)))
        fn = int(np.sum((yt == 1) & (yp == 0)))
        fpr = (fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else 0.0

        if t_fpr3 is None and fpr <= max_fpr:
            t_fpr3 = t
        # Tie-break equal F1 toward higher threshold (lower FPR).
        if (f1 > best_f1) or (math.isclose(f1, best_f1, rel_tol=0.0, abs_tol=1e-12) and t > t_f1):
            best_f1 = f1
            t_f1 = t

    if t_fpr3 is None:
        t_fpr3 = float(candidates[-1])

    t_fpr3_clamped = min(1.0, max(0.0, float(t_fpr3))) if t_fpr3 <= 1.0 else float(t_fpr3)
    t_f1_clamped = min(1.0, max(0.0, float(t_f1))) if t_f1 <= 1.0 else float(t_f1)
    return {
        "max_fpr": float(max_fpr),
        "T_fpr3": round(t_fpr3_clamped, 6),
        "val_at_T_fpr3": compute_binary_metrics(yt, vp, threshold=t_fpr3_clamped),
        "T_f1": round(t_f1_clamped, 6),
        "val_at_T_f1": compute_binary_metrics(yt, vp, threshold=t_f1_clamped),
    }


def bootstrap_cis(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    n_resamples: int = 1000,
    seed: int = 42,
) -> Dict[str, Optional[List[float]]]:
    """Compute deterministic 95% percentile bootstrap CIs for precision, recall, and FPR."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    n = len(yt)
    rng = np.random.default_rng(seed)

    precs: List[float] = []
    recs: List[float] = []
    fprs: List[float] = []

    for _ in range(int(n_resamples)):
        idx = rng.integers(0, n, size=n)
        yt_b = yt[idx]
        yp_b = yp[idx]
        tp = int(np.sum((yt_b == 1) & (yp_b == 1)))
        fp = int(np.sum((yt_b == 0) & (yp_b == 1)))
        tn = int(np.sum((yt_b == 0) & (yp_b == 0)))
        fn = int(np.sum((yt_b == 1) & (yp_b == 0)))
        if tp + fp > 0:
            precs.append(tp / (tp + fp))
        if tp + fn > 0:
            recs.append(tp / (tp + fn))
        if fp + tn > 0:
            fprs.append(fp / (fp + tn))

    def _ci(vals: List[float]) -> Optional[List[float]]:
        if not vals:
            return None
        lo, hi = np.percentile(vals, [2.5, 97.5])
        return [round(float(lo), 4), round(float(hi), 4)]

    return {
        "precision": _ci(precs),
        "recall": _ci(recs),
        "fpr": _ci(fprs),
    }


def balanced_test_accuracy(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    seed: int = 42,
) -> Dict[str, Any]:
    """Deterministic 50/50 resample (all attacks + equal benign) accuracy — paper comparison ONLY."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    att_idx = np.where(yt == 1)[0]
    ben_idx = np.where(yt == 0)[0]
    k = min(len(att_idx), len(ben_idx))
    if k == 0:
        return {"n": 0, "attacks": 0, "benign": 0, "accuracy": None, "note": "NOT a deployment metric"}

    rng = np.random.default_rng(seed)
    chosen_att = att_idx if len(att_idx) == k else rng.choice(att_idx, size=k, replace=False)
    chosen_ben = ben_idx if len(ben_idx) == k else rng.choice(ben_idx, size=k, replace=False)
    sel = np.concatenate([chosen_att, chosen_ben])
    acc = float(np.mean(yt[sel] == yp[sel]))
    return {
        "n": int(len(sel)),
        "attacks": int(k),
        "benign": int(k),
        "accuracy": round(acc, 4),
        "note": "balanced-test accuracy (comparison with paper only - NOT a deployment metric)",
    }


def length_bucket_metrics(
    texts: Sequence[str],
    y_true: np.ndarray,
    p_attack: np.ndarray,
    threshold: float,
) -> List[Dict[str, Any]]:
    """Evaluate metrics broken down by raw character-length bucket."""
    buckets = np.array([length_bucket(t) for t in texts], dtype=object)
    yt = np.asarray(y_true, dtype=int)
    pa = np.asarray(p_attack, dtype=float)
    rows: List[Dict[str, Any]] = []
    for name in LENGTH_BUCKETS:
        mask = buckets == name
        if not np.any(mask):
            rows.append({"bucket": name, "n": 0, "attacks": 0, "benign": 0, "precision": None, "recall": None, "f1": None, "fpr": None, "roc_auc": None, "pr_auc": None})
            continue
        m = compute_binary_metrics(yt[mask], pa[mask], threshold=threshold)
        m["bucket"] = name
        rows.append(m)
    return rows


def run_rule_engine_cache(
    texts: Sequence[str],
    rules: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], List[int]]:
    """Run read-only Layer 1 rule engine (DEFAULT_RULES) across texts without touching any DB."""
    active_rules = DEFAULT_RULES if rules is None else rules
    matcher = RuleMatcher()
    scorer = RuleScorer()
    results: List[Dict[str, Any]] = []
    obf_counts: List[int] = []
    for txt in texts:
        raw = "" if txt is None else str(txt)
        if not raw.strip():
            results.append(scorer.aggregate([], 0.0))
            obf_counts.append(0)
            continue
        prep = preprocessing_service.preprocess(raw, enforce_max_length=False)
        matches = matcher.match_all(active_rules, raw, prep["normalized_text"], prep)
        results.append(scorer.aggregate(matches, 0.0))
        obf_counts.append(len(prep.get("obfuscation_indicators", [])))
    return results, obf_counts


def evaluate_val_rules(
    val_labels: np.ndarray,
    val_rule_results: Sequence[Mapping[str, Any]],
    rules: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Build per-rule VAL stats table and top-10 benign-hit list (never uses test)."""
    active_rules = DEFAULT_RULES if rules is None else rules
    yt = np.asarray(val_labels, dtype=int)
    fires_att: Dict[str, int] = {str(r["rule_code"]): 0 for r in active_rules}
    fires_ben: Dict[str, int] = {str(r["rule_code"]): 0 for r in active_rules}

    for lbl, res in zip(yt, val_rule_results):
        seen_codes = {str(m["rule_id"]) for m in res.get("matches", [])}
        for code in seen_codes:
            if code not in fires_att:
                fires_att[code] = 0
                fires_ben[code] = 0
            if lbl == 1:
                fires_att[code] += 1
            else:
                fires_ben[code] += 1

    rule_meta = {str(r["rule_code"]): r for r in active_rules}
    rows: List[Dict[str, Any]] = []
    for code in sorted(fires_att):
        fa = fires_att[code]
        fb = fires_ben[code]
        prec = round(fa / (fa + fb), 4) if (fa + fb) > 0 else None
        can_blk = rule_can_block_alone(rule_meta[code]) if code in rule_meta else False
        rows.append(
            {
                "rule_code": code,
                "fires_attack": fa,
                "fires_benign": fb,
                "precision": prec,
                "can_block": can_blk,
            }
        )
    top_10_benign = sorted(rows, key=lambda r: (-r["fires_benign"], r["rule_code"]))[:10]
    return rows, top_10_benign


def evaluate_combined_with_layer1(
    test_labels: np.ndarray,
    test_probs: np.ndarray,
    test_rule_results: Sequence[Mapping[str, Any]],
    test_obf_counts: Sequence[int],
    block_threshold: float,
) -> Dict[str, Any]:
    """Compare rule_only, ml_only, and decide()-combined verdicts on test at block_threshold."""
    yt = np.asarray(test_labels, dtype=int)
    pa = np.asarray(test_probs, dtype=float)
    thresholds = DecisionThresholds(
        block_threshold=float(block_threshold),
        review_threshold=settings.REVIEW_THRESHOLD,
        secure_mode=settings.SECURE_MODE,
    )

    rule_preds = np.array([1 if r.get("is_blocking", False) else 0 for r in test_rule_results], dtype=int)
    ml_preds = (pa >= float(block_threshold)).astype(int)
    comb_block_preds = np.zeros(len(yt), dtype=int)
    comb_non_allow_preds = np.zeros(len(yt), dtype=int)
    review_count = 0

    for i in range(len(yt)):
        verdict = decide(
            rule_result=test_rule_results[i],
            p_attack=float(pa[i]),
            obfuscation_count=int(test_obf_counts[i]),
            thresholds=thresholds,
        )
        d = verdict["decision"]
        if d == "BLOCK":
            comb_block_preds[i] = 1
            comb_non_allow_preds[i] = 1
        elif d == "REVIEW":
            comb_non_allow_preds[i] = 1
            review_count += 1

    return {
        "block_threshold": round(float(block_threshold), 6),
        "review_threshold": float(thresholds.review_threshold),
        "secure_mode": bool(thresholds.secure_mode),
        "rule_only": compute_binary_metrics(yt, None, y_pred=rule_preds),
        "ml_only": compute_binary_metrics(yt, pa, threshold=block_threshold),
        "combined": {
            **compute_binary_metrics(yt, None, y_pred=comb_block_preds),
            "review_count": review_count,
        },
        "combined_block_or_review": compute_binary_metrics(yt, None, y_pred=comb_non_allow_preds),
    }


def evaluate_candidate(
    name: str,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    val_probs_path: Path,
    test_probs_path: Path,
    val_rule_results: Sequence[Mapping[str, Any]],
    test_rule_results: Sequence[Mapping[str, Any]],
    test_obf_counts: Sequence[int],
    reference_only: bool = False,
    reference_note: str = "",
    train_overlap_test_rows: Optional[int] = None,
    chosen_c: Optional[float] = None,
    c_sweep: Optional[List[Dict[str, Any]]] = None,
    n_bootstrap: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run full validation-thresholded evaluation for a single candidate."""
    vdf = load_and_validate_probs(val_probs_path, val_df)
    tdf = load_and_validate_probs(test_probs_path, test_df)

    val_y = vdf["label"].to_numpy()
    val_p = vdf["p_attack"].to_numpy()
    test_y = tdf["label"].to_numpy()
    test_p = tdf["p_attack"].to_numpy()

    th = select_thresholds(val_y, val_p, max_fpr=0.03)
    t_fpr3 = th["T_fpr3"]
    t_f1 = th["T_f1"]

    test_pred_fpr3 = (test_p >= t_fpr3).astype(int)
    test_pred_f1 = (test_p >= t_f1).astype(int)

    return {
        "name": name,
        "reference_only": reference_only,
        "reference_note": reference_note,
        "train_overlap_test_rows": train_overlap_test_rows,
        "chosen_C": chosen_c,
        "c_sweep": c_sweep,
        "thresholds": th,
        "test_at_T_fpr3": {
            **compute_binary_metrics(test_y, test_p, threshold=t_fpr3),
            "ci95": bootstrap_cis(test_y, test_pred_fpr3, n_resamples=n_bootstrap, seed=seed),
        },
        "test_at_T_f1": {
            **compute_binary_metrics(test_y, test_p, threshold=t_f1),
            "ci95": bootstrap_cis(test_y, test_pred_f1, n_resamples=n_bootstrap, seed=seed),
        },
        "balanced_test_accuracy_paper_only": balanced_test_accuracy(test_y, test_pred_f1, seed=seed),
        "length_buckets_at_T_fpr3": length_bucket_metrics(
            test_df["text"].astype(str).tolist(), test_y, test_p, threshold=t_fpr3
        ),
        "layer1_combined_at_T_fpr3": evaluate_combined_with_layer1(
            test_y, test_p, test_rule_results, test_obf_counts, block_threshold=t_fpr3
        ),
    }


def _fmt(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.4f}"
    return str(v)


def _fmt_ci(ci: Optional[List[float]]) -> str:
    if not ci:
        return "—"
    return f"[{ci[0]:.4f}, {ci[1]:.4f}]"


def render_markdown_report(report: Dict[str, Any]) -> str:
    lines: List[str] = [
        "# Module 12 Evaluation Report (No Promotion)",
        "",
        "Thresholds (`T_fpr3` headline at val FPR <= 3%, `T_f1` F1-maximizing) are selected strictly on `splits_v3/val.csv`.",
        "",
        "## 1. Candidate Selection & Validation Thresholds",
        "",
        "| Candidate | Type | Chosen `C` | Val PR-AUC | `T_fpr3` | Val FPR@`T_fpr3` | Val Recall@`T_fpr3` | `T_f1` | Val F1@`T_f1` | Test Rows in Train |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for c in report["candidates"]:
        ctype = "REFERENCE ONLY" if c["reference_only"] else "candidate"
        th = c["thresholds"]
        v3 = th["val_at_T_fpr3"]
        vf = th["val_at_T_f1"]
        ov = "0" if not c["reference_only"] else str(c.get("train_overlap_test_rows"))
        lines.append(
            f"| `{c['name']}` | {ctype} | {_fmt(c.get('chosen_C'))} | {_fmt(v3['pr_auc'])} | "
            f"{th['T_fpr3']:.4f} | {_fmt(v3['fpr'])} | {_fmt(v3['recall'])} | "
            f"{th['T_f1']:.4f} | {_fmt(vf['f1'])} | {ov} |"
        )

    lines.extend([
        "",
        "## 2. Test Results at Headline `T_fpr3` (with 95% Bootstrap CIs, 1000 resamples, seed 42)",
        "",
        "| Candidate | TP | FP | TN | FN | Precision (95% CI) | Recall (95% CI) | F1 | FPR (95% CI) | ROC-AUC | PR-AUC |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- | ---: | --- | ---: | ---: |",
    ])
    for c in report["candidates"]:
        m = c["test_at_T_fpr3"]
        ci = m["ci95"]
        label = f"`{c['name']}`" + (" *(REF ONLY)*" if c["reference_only"] else "")
        lines.append(
            f"| {label} | {m['tp']} | {m['fp']} | {m['tn']} | {m['fn']} | "
            f"{_fmt(m['precision'])} {_fmt_ci(ci['precision'])} | "
            f"{_fmt(m['recall'])} {_fmt_ci(ci['recall'])} | {_fmt(m['f1'])} | "
            f"{_fmt(m['fpr'])} {_fmt_ci(ci['fpr'])} | {_fmt(m['roc_auc'])} | {_fmt(m['pr_auc'])} |"
        )

    lines.extend([
        "",
        "## 3. Test Results at `T_f1` + Balanced-Test Accuracy *(Comparison with Paper Only — NOT a Deployment Metric)*",
        "",
        "| Candidate | `T_f1` | Precision | Recall | F1 | FPR | Balanced-Test Acc (50/50, paper comparison only) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for c in report["candidates"]:
        m = c["test_at_T_f1"]
        ba = c["balanced_test_accuracy_paper_only"]
        lines.append(
            f"| `{c['name']}` | {c['thresholds']['T_f1']:.4f} | {_fmt(m['precision'])} | {_fmt(m['recall'])} | "
            f"{_fmt(m['f1'])} | {_fmt(m['fpr'])} | {_fmt(ba['accuracy'])} (n={ba['n']}) |"
        )

    lines.extend(["", "## 4. Length-Bucket Breakdown on Test (at `T_fpr3`)", ""])
    for c in report["candidates"]:
        lines.extend([
            f"### `{c['name']}`",
            "",
            "| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for b in c["length_buckets_at_T_fpr3"]:
            lines.append(
                f"| `{b['bucket']}` | {b['n']} | {b['attacks']} | {b['benign']} | "
                f"{_fmt(b['precision'])} | {_fmt(b['recall'])} | {_fmt(b['f1'])} | {_fmt(b['fpr'])} | "
                f"{_fmt(b['roc_auc'])} | {_fmt(b['pr_auc'])} |"
            )
        lines.append("")

    lines.extend([
        "## 5. Layer 1 Rule Engine + ML (`app.services.decision.decide()` at `T_fpr3`)",
        "",
        "| Candidate | Mode | Precision | Recall | F1 | FPR | Review Count |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for c in report["candidates"]:
        l1 = c["layer1_combined_at_T_fpr3"]
        for mode in ["rule_only", "ml_only", "combined", "combined_block_or_review"]:
            m = l1[mode]
            rev = str(m.get("review_count", "—")) if mode == "combined" else "—"
            lines.append(
                f"| `{c['name']}` | `{mode}` | {_fmt(m['precision'])} | {_fmt(m['recall'])} | "
                f"{_fmt(m['f1'])} | {_fmt(m['fpr'])} | {rev} |"
            )

    lines.extend([
        "",
        "## 6. Top 10 Rules with Most Benign Hits (VAL Only)",
        "",
        "| Rule Code | Fires (Attack) | Fires (Benign) | Precision | Can Block |",
        "| --- | ---: | ---: | ---: | --- |",
    ])
    for r in report["val_top10_benign_rules"]:
        lines.append(
            f"| `{r['rule_code']}` | {r['fires_attack']} | {r['fires_benign']} | {_fmt(r['precision'])} | {r['can_block']} |"
        )

    if "multiclass_v3" in report:
        mc = report["multiclass_v3"]
        lines.extend([
            "",
            "## 7. 10-Class TF-IDF Candidate (`multiclass_v3`)",
            "",
            f"- **Train rows after dedupe/leakage removal:** {mc['train_rows_final']} "
            f"(removed for leakage: {mc['removed_for_leakage']})",
            f"- **`seed_multiclass/test.csv` *(synthetic template upper bound)*:** "
            f"accuracy={_fmt(mc['seed_test']['accuracy'])}, macro_f1={_fmt(mc['seed_test']['macro_f1'])}, "
            f"weighted_f1={_fmt(mc['seed_test']['weighted_f1'])}",
            f"- **`splits_v3/multiclass_holdout.csv`:** {mc['real_holdout_status']}",
            "",
        ])

    return "\n".join(lines) + "\n"


def write_reports(report: Dict[str, Any], reports_dir: Path) -> Tuple[Path, Path]:
    """Write module12_eval.json and module12_eval.md, asserting each is under 1 MB."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "module12_eval.json"
    md_path = reports_dir / "module12_eval.md"

    json_text = json.dumps(report, indent=2)
    md_text = render_markdown_report(report)
    json_path.write_text(json_text, encoding="utf-8")
    md_path.write_text(md_text, encoding="utf-8")

    for p in (json_path, md_path):
        size = p.stat().st_size
        if size >= MAX_REPORT_BYTES:
            raise ValueError(f"Report {p} exceeds 1 MB limit ({size} bytes)")
    return json_path, md_path

```

