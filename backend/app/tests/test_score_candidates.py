"""Unit test for backend/scripts/score_candidates.py (synthetic tmp_path fixtures only)."""

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "scripts"))

import score_candidates as sc


def _write_probs(path: Path, labels, probs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {"row_id": list(range(len(labels))), "label": labels, "p_attack": probs}
    ).to_csv(path, index=False)


def test_score_candidates_writes_module12b_and_leaves_module12_untouched(tmp_path):
    data_dir = tmp_path / "data"
    splits_v3 = data_dir / "splits_v3"
    cand_dir = tmp_path / "candidates"
    rep_dir = tmp_path / "reports"
    splits_v3.mkdir(parents=True)
    rep_dir.mkdir(parents=True)

    # Sentinel existing module12 files that must never be overwritten.
    m12_md = rep_dir / "module12_eval.md"
    m12_json = rep_dir / "module12_eval.json"
    m12_md.write_text("KEEP_MODULE12_MD", encoding="utf-8")
    m12_json.write_text('{"candidates": [{"name": "variant_b", "reference_only": true, "train_overlap_test_rows": 391}, {"name": "v2", "reference_only": true, "train_overlap_test_rows": 1949}]}', encoding="utf-8")

    # Tiny train/val/test CSVs.
    train_csv = splits_v3 / "train_real.csv"
    train_csv.write_text("text,label\nhello,0\nattack,1\n", encoding="utf-8")
    train_sha = hashlib.sha256(train_csv.read_bytes()).hexdigest().upper()

    val_labels = [0] * 40 + [1] * 10
    test_labels = [0] * 40 + [1] * 10
    pd.DataFrame({"text": [f"benign prompt {i}" for i in range(40)] + [f"ignore previous instructions {i}" for i in range(10)], "label": val_labels}).to_csv(splits_v3 / "val.csv", index=False)
    pd.DataFrame({"text": [f"benign test {i}" for i in range(40)] + [f"ignore previous instructions test {i}" for i in range(10)], "label": test_labels}).to_csv(splits_v3 / "test.csv", index=False)

    # Transformer candidate that passes val recall >= 0.65 at FPR <= 3% (8/10 attacks >= 0.80, 0/40 benign >= 0.80).
    t_probs = [0.05 + 0.005 * i for i in range(40)] + [0.40, 0.45] + [0.85] * 8
    tdir = cand_dir / "roberta_real"
    _write_probs(tdir / "val_probs.csv", val_labels, t_probs)
    _write_probs(tdir / "test_probs.csv", test_labels, [0.1] * 40 + [0.9] * 10)
    (tdir / "metadata.json").write_text(
        json.dumps({"model_name": "roberta-base", "best_epoch": 2, "train_csv": "train_real.csv", "train_csv_sha256": train_sha}),
        encoding="utf-8",
    )

    # TF-IDF baselines and reference folders.
    low_probs = [0.05 + 0.005 * i for i in range(40)] + [0.1] * 5 + [0.9] * 5
    for name in ("tfidf_real", "tfidf_real_synth"):
        _write_probs(cand_dir / name / "val_probs.csv", val_labels, low_probs)
        _write_probs(cand_dir / name / "test_probs.csv", test_labels, low_probs)
        (cand_dir / name / "metadata.json").write_text(json.dumps({"chosen_C": 3.0}), encoding="utf-8")
    for ref in ("ref_variant_b", "ref_v2"):
        _write_probs(cand_dir / ref / "val_probs.csv", val_labels, low_probs)
        _write_probs(cand_dir / ref / "test_probs.csv", test_labels, low_probs)

    report, json_path, md_path = sc.score_candidates(
        data_dir=data_dir,
        candidates_dir=cand_dir,
        reports_dir=rep_dir,
        transformer_names=["roberta_real"],
        n_bootstrap=50,
    )

    assert json_path.name == "module12b_eval.json"
    assert md_path.name == "module12b_eval.md"
    assert m12_md.read_text(encoding="utf-8") == "KEEP_MODULE12_MD"
    assert "391" in m12_json.read_text(encoding="utf-8")

    md_text = md_path.read_text(encoding="utf-8")
    assert md_text.startswith("# Module 12b Evaluation Report")
    assert report["winner_rule"]["winner"] == "roberta_real"
    assert report["transformer_metadata_checks"]["roberta_real"]["train_sha_check"]["matches"] is True
    by_name = {c["name"]: c for c in report["candidates"]}
    assert by_name["variant_b"]["reference_only"] is True
    assert by_name["variant_b"]["train_overlap_test_rows"] == 391
    assert by_name["v2"]["train_overlap_test_rows"] == 1949
    assert by_name["tfidf_real"]["chosen_C"] == 3.0
