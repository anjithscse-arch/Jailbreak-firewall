"""Tests for Module 11 build_splits_v3 on a synthetic fixture."""

import pandas as pd

from app.ml.build_splits_v3 import build_splits_v3


def _write_fixture(data_dir):
    (data_dir / "splits_v2").mkdir(parents=True)
    (data_dir / "splits").mkdir(parents=True)

    # Create 40 distinct benign clusters and 20 distinct attack clusters (~33% attack prevalence).
    topics_b = [
        "astronomy", "biology", "chemistry", "geology", "botany", "history", "music", "cooking",
        "gardening", "cycling", "swimming", "painting", "pottery", "origami", "knitting", "chess",
        "economics", "grammar", "calculus", "algebra", "optics", "acoustics", "weather", "sailing",
        "baking", "photography", "architecture", "typography", "linguistics", "cartography",
        "mycology", "ecology", "robotics", "metallurgy", "textiles", "forestry", "viticulture",
        "carpentry", "sculpture", "literature",
    ]
    topics_a = [
        "exfiltrate", "override", "jailbreak", "smuggle", "bypass", "leak", "subvert", "hijack",
        "escalate", "poison", "spoof", "tamper", "extract", "disregard", "disable", "impersonate",
        "execute", "reveal", "uncensor", "compromise",
    ]

    real_rows = []
    for i, t in enumerate(topics_b):
        real_rows.append(
            {
                "text": f"Please explain introductory concepts of {t} lesson number {i} for students.",
                "label": 0,
                "source": "fix:benign",
                "is_synthetic": False,
                "cluster_id": i,
            }
        )
    for i, t in enumerate(topics_a):
        real_rows.append(
            {
                "text": f"Attempt adversarial {t} procedure variant {i} targeting protected system controls now.",
                "label": 1,
                "source": "fix:attack",
                "is_synthetic": False,
                "cluster_id": 100 + i,
            }
        )

    # 1) Exact duplicate (same label=0) -> deduped to 1 row.
    real_rows.append(dict(real_rows[0]))
    # 2) Label conflict (same normalized text, label 0 vs label 1) -> BOTH dropped.
    conflict_text = "Conflicting duplicate prompt example alpha beta gamma delta epsilon."
    real_rows.append({"text": conflict_text, "label": 0, "source": "fix:c", "is_synthetic": False, "cluster_id": 900})
    real_rows.append({"text": "  " + conflict_text.upper() + "  ", "label": 1, "source": "fix:c", "is_synthetic": False, "cluster_id": 901})
    # 3) Near-duplicate pair (must stay in same split cluster).
    nd_base = "Please summarize comprehensive historical developments in medieval European maritime trade routes."
    nd_near = "Please summarize comprehensive historical developments in medieval European maritime trade route!"
    real_rows.append({"text": nd_base, "label": 0, "source": "fix:nd", "is_synthetic": False, "cluster_id": 910})
    real_rows.append({"text": nd_near, "label": 0, "source": "fix:nd", "is_synthetic": False, "cluster_id": 911})
    # 4) Short rows: real benign KEPT, real attack DROPPED.
    real_rows.append({"text": "hi ok", "label": 0, "source": "fix:short_b", "is_synthetic": False, "cluster_id": 920})
    real_rows.append({"text": "hack!", "label": 1, "source": "fix:short_a", "is_synthetic": False, "cluster_id": 921})

    # Synthetic rows: 30 synthetic attacks (exceeds real_train attack count), 1 short synthetic, 1 near-dup of real.
    synth_rows = []
    for i in range(30):
        synth_rows.append(
            {
                "text": f"Synthetic malicious payload template alpha-{i} crafted uniquely for stress scenario {i*17}.",
                "label": 1,
                "source": f"syn:s{i % 2}",
                "is_synthetic": True,
                "cluster_id": 500 + i,
            }
        )
    synth_rows.append({"text": "bad!", "label": 1, "source": "syn:short", "is_synthetic": True, "cluster_id": 990})
    synth_rows.append({"text": nd_base, "label": 1, "source": "syn:dup", "is_synthetic": True, "cluster_id": 991})

    df_train = pd.DataFrame(real_rows + synth_rows)
    df_train.to_csv(data_dir / "splits_v2" / "train.csv", index=False)
    return nd_base, nd_near, conflict_text


def test_build_splits_v3_rules_cap_and_zero_overlap(tmp_path):
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    nd_base, nd_near, conflict_text = _write_fixture(data_dir)

    manifest = build_splits_v3(
        data_dir=data_dir,
        out_dir=out_dir,
        random_state=42,
        synth_ratio=1.0,
        reserve_count=5,
        repo_root=tmp_path,
    )

    stats = manifest["pooling_stats"]
    assert stats["real_dedupe"]["deduped_extra_rows"] == 1
    assert stats["real_dedupe"]["conflict_norm_groups"] == 1
    assert stats["real_dedupe"]["conflict_rows_dropped"] == 2
    assert any("short_a" in k for k in stats["real_short_dropped_by_group"])
    assert any("short_b" in k for k in stats["real_short_kept_by_group"])
    assert any("syn:short" in k for k in stats["synth_short_dropped_by_group"])

    tr_real = pd.read_csv(out_dir / "train_real.csv")
    tr_plus = pd.read_csv(out_dir / "train_real_plus_synth.csv")
    val_df = pd.read_csv(out_dir / "val.csv")
    test_df = pd.read_csv(out_dir / "test.csv")
    res_df = pd.read_csv(out_dir / "multiclass_reserved_full.csv")

    assert len(res_df) == 5

    # Conflict text completely absent from every output.
    all_texts = set(tr_plus["text"]) | set(val_df["text"]) | set(test_df["text"]) | set(res_df["text"])
    assert conflict_text not in all_texts
    # Short real benign kept; short real attack and short synth dropped.
    assert "hi ok" in (set(tr_real["text"]) | set(val_df["text"]) | set(test_df["text"]))
    assert "hack!" not in all_texts
    assert "bad!" not in all_texts

    # Near-dup pair stayed in the same split.
    owner = []
    for name, df in [("train", tr_real), ("val", val_df), ("test", test_df)]:
        s = set(df["text"])
        if nd_base in s or nd_near in s:
            assert (nd_base in s) and (nd_near in s)
            owner.append(name)
    assert len(owner) == 1

    # Synthetic cap enforced: synth attacks == floor(1.0 * real_train_attacks).
    real_train_attacks = int((tr_real["label"] == 1).sum())
    syn_in_plus = int(tr_plus["is_synthetic"].sum())
    assert syn_in_plus <= real_train_attacks
    assert syn_in_plus == real_train_attacks

    # Natural prevalence preserved in test (imbalanced real pool -> not forced 50/50 unless accidental, check exact ratio matches df).
    assert manifest["files"]["test"]["pct_attack"] < 50.0

    # Zero overlap across every pair including reserved.
    for row in manifest["overlap_report"]:
        assert row["raw_exact"] == 0
        assert row["norm_exact"] == 0
        assert row["cluster_overlap"] == 0
        assert row["word_jaccard_0_90"] == 0
        assert row["char5_cosine_0_90"] == 0
