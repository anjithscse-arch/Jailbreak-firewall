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
