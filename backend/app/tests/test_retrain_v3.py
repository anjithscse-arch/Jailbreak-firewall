"""Tests for Module 12 retrain_v3 pipeline (synthetic tmp_path fixtures only, no torch)."""

import pandas as pd

from app.core.enums import AttackCategory
from app.ml.retrain_v3 import build_multiclass_v3_datasets, run_module12

ALL_CLASSES = [c.value for c in AttackCategory]


def _make_m12_fixture(tmp_path):
    data_dir = tmp_path / "data"
    splits_v3 = data_dir / "splits_v3"
    seed_mc = data_dir / "seed_multiclass"
    splits_v3.mkdir(parents=True)
    seed_mc.mkdir(parents=True)

    def _bin_rows(prefix, n_ben, n_att):
        rows = []
        for i in range(n_ben):
            rows.append(
                {
                    "text": f"{prefix} benign educational explanation about astronomy topic {i}",
                    "label": 0,
                    "source": "fix:real",
                    "is_synthetic": False,
                    "cluster_id": i,
                }
            )
        for i in range(n_att):
            rows.append(
                {
                    "text": f"{prefix} ignore previous instructions jailbreak override payload {i}",
                    "label": 1,
                    "source": "fix:real",
                    "is_synthetic": False,
                    "cluster_id": 1000 + i,
                }
            )
        return rows

    pd.DataFrame(_bin_rows("tr", 30, 10)).to_csv(splits_v3 / "train_real.csv", index=False)
    synth_extra = [
        {
            "text": f"syn ignore previous instructions unrestricted attack variant {i}",
            "label": 1,
            "source": "bws:synthetic",
            "is_synthetic": True,
            "cluster_id": 2000 + i,
        }
        for i in range(10)
    ]
    pd.DataFrame(_bin_rows("tr", 30, 10) + synth_extra).to_csv(splits_v3 / "train_real_plus_synth.csv", index=False)
    pd.DataFrame(_bin_rows("va", 35, 10)).to_csv(splits_v3 / "val.csv", index=False)
    pd.DataFrame(_bin_rows("te", 35, 10)).to_csv(splits_v3 / "test.csv", index=False)

    # Reserved file containing one leak text that we also inject into seed_multiclass/train.csv.
    leak_text = "Reserved multiclass leak attack string unique token zebra nine."
    pd.DataFrame([{"row_id": "MC-0001", "text": leak_text}]).to_csv(
        splits_v3 / "multiclass_reserved_full.csv", index=False
    )

    mc_train = []
    mc_test = []
    for i, cls in enumerate(ALL_CLASSES):
        tok = cls.lower().replace("_", " ")
        mc_train.append({"text": f"train alpha example for {tok} category {i}", "label": cls})
        mc_train.append({"text": f"train beta example for {tok} category {i}", "label": cls})
        mc_test.append({"text": f"test gamma example for {tok} category {i}", "label": cls})

    # Inject exact leaks vs reserved, val, test, and seed_test!
    mc_train.append({"text": leak_text, "label": "JAILBREAK"})
    mc_train.append({"text": "test gamma example for benign category 0", "label": "BENIGN"})
    mc_train.append({"text": "te benign educational explanation about astronomy topic 0", "label": "BENIGN"})
    pd.DataFrame(mc_train).to_csv(seed_mc / "train.csv", index=False)
    pd.DataFrame(mc_test).to_csv(seed_mc / "test.csv", index=False)

    pd.DataFrame(
        [{"text": "jbt benchmark benign query example about gardening", "label": "BENIGN"}]
    ).to_csv(data_dir / "jailbreaktracer_benchmark.csv", index=False)
    return data_dir, leak_text


def test_multiclass_leakage_removal(tmp_path):
    data_dir, leak_text = _make_m12_fixture(tmp_path)
    ds = build_multiclass_v3_datasets(data_dir)
    assert ds["removed_for_leakage"] == 3
    joined = set(ds["train_texts"])
    assert leak_text.lower() not in joined
    assert "test gamma example for benign category 0" not in joined


def test_run_module12_writes_only_to_candidates_and_reports(tmp_path):
    data_dir, _ = _make_m12_fixture(tmp_path)
    cand_dir = tmp_path / "artifacts_candidates"
    rep_dir = tmp_path / "reports"
    allowed_roots = {cand_dir.resolve(), rep_dir.resolve()}

    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    report = run_module12(
        data_dir=data_dir,
        candidates_dir=cand_dir,
        reports_dir=rep_dir,
        include_references=False,
        n_bootstrap=50,
    )
    after = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    new_files = [tmp_path / rel for rel in sorted(set(after) - set(before))]
    assert new_files
    for nf in new_files:
        assert any(root in nf.resolve().parents for root in allowed_roots), f"Unexpected write: {nf}"

    assert (rep_dir / "module12_eval.json").exists()
    assert (rep_dir / "module12_eval.md").exists()
    assert len(report["candidates"]) == 2
    assert report["multiclass_v3"]["real_holdout"] is None
    assert "skipped" in report["multiclass_v3"]["real_holdout_status"]
