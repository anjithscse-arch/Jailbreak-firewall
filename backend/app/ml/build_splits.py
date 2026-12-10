"""Build deduplicated, leakage-free binary splits for real and synthetic datasets."""

import re
import zipfile
from itertools import combinations
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
from sklearn.model_selection import train_test_split

from app.config import settings
from app.core.enums import AttackCategory


def normalize_for_dedup(text: str) -> str:
    """Lowercase, collapse whitespace, and strip for exact-duplicate detection."""
    return re.sub(r"\s+", " ", str(text).lower()).strip()


def _dedup_records(
    rows: List[Dict[str, object]],
    seen_norms: set,
) -> Tuple[List[Dict[str, object]], int]:
    """Keep first occurrence of each normalized text not already in seen_norms."""
    kept: List[Dict[str, object]] = []
    removed = 0
    for row in rows:
        norm = normalize_for_dedup(str(row["text"]))
        if norm in seen_norms:
            removed += 1
            continue
        seen_norms.add(norm)
        kept.append(row)
    return kept, removed


def build_leakage_free_splits(random_state: int = 42) -> Dict[str, pd.DataFrame]:
    """Create stratified 70/15/15 real splits and binary synthetic splits with zero cross-split overlap."""
    repo_root = settings.BASE_DIR.parent
    zip_path = repo_root / "DATABASE" / "Dataset.zip"
    bench_path = settings.DATA_DIR / "jailbreaktracer_benchmark.csv"
    prompts_path = settings.DATA_DIR / "prompts.csv"
    splits_dir = settings.DATA_DIR / "splits"
    splits_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load all three sources read-only
    with zipfile.ZipFile(zip_path, "r") as zf:
        with zf.open("jailbreak_prompts_balanced_real_only.csv") as f:
            df_real_only = pd.read_csv(f)

    df_bench = pd.read_csv(bench_path)
    df_synth = pd.read_csv(prompts_path)

    seen_norms: set = set()

    # Source 1: real_only
    real_only_rows = [
        {
            "text": str(r["prompt"]),
            "label": int(r["label"]),
            "source": str(r["source"]),
        }
        for _, r in df_real_only.iterrows()
    ]
    real_only_kept, real_only_removed = _dedup_records(real_only_rows, seen_norms)

    # Source 2: jailbreaktracer_benchmark
    bench_rows = [
        {
            "text": str(r["text"]),
            "label": 0 if str(r["label"]).strip() == AttackCategory.BENIGN.value else 1,
            "source": str(r["source"]),
        }
        for _, r in df_bench.iterrows()
    ]
    bench_kept, bench_removed = _dedup_records(bench_rows, seen_norms)

    # Source 3: synthetic prompts.csv (preserve original split assignment after cross-source dedup)
    synth_rows = [
        {
            "text": str(r["text"]),
            "label": 0 if str(r["label"]).strip() == AttackCategory.BENIGN.value else 1,
            "source": str(r["source"]),
            "orig_split": str(r["split"]).strip(),
        }
        for _, r in df_synth.iterrows()
    ]
    synth_kept, synth_removed = _dedup_records(synth_rows, seen_norms)

    print("=== Deduplication Summary (normalized: lowercase, collapsed whitespace, strip) ===")
    print(f"real_only:               raw={len(real_only_rows)}, kept={len(real_only_kept)}, removed={real_only_removed}")
    print(f"jailbreaktracer_bench:   raw={len(bench_rows)}, kept={len(bench_kept)}, removed={bench_removed}")
    print(f"prompts.csv (synthetic): raw={len(synth_rows)}, kept={len(synth_kept)}, removed={synth_removed}")
    print(f"total real combined:     {len(real_only_kept) + len(bench_kept)}")

    # 2. Stratified 70/15/15 split on combined real data
    df_real = pd.DataFrame(real_only_kept + bench_kept)[["text", "label", "source"]]
    real_train, real_temp = train_test_split(
        df_real,
        test_size=0.30,
        stratify=df_real["label"],
        random_state=random_state,
    )
    real_val, real_test = train_test_split(
        real_temp,
        test_size=0.50,
        stratify=real_temp["label"],
        random_state=random_state,
    )

    real_train = real_train.reset_index(drop=True)
    real_val = real_val.reset_index(drop=True)
    real_test = real_test.reset_index(drop=True)

    # 3. Binary synthetic splits from prompts.csv's own split (train+val -> synthetic_train, test -> synthetic_test)
    df_synth_kept = pd.DataFrame(synth_kept)
    synthetic_train = df_synth_kept[df_synth_kept["orig_split"].isin(["train", "val"])][
        ["text", "label", "source"]
    ].reset_index(drop=True)
    synthetic_test = df_synth_kept[df_synth_kept["orig_split"] == "test"][
        ["text", "label", "source"]
    ].reset_index(drop=True)

    splits: Dict[str, pd.DataFrame] = {
        "real_train": real_train,
        "real_val": real_val,
        "real_test": real_test,
        "synthetic_train": synthetic_train,
        "synthetic_test": synthetic_test,
    }

    for name, split_df in splits.items():
        out_path = splits_dir / f"{name}.csv"
        split_df.to_csv(out_path, index=False)

    print("\n=== Split Row Counts & Class Balance ===")
    for name, split_df in splits.items():
        n_total = len(split_df)
        n_attack = int((split_df["label"] == 1).sum())
        n_benign = int((split_df["label"] == 0).sum())
        pct_attack = (n_attack / n_total * 100.0) if n_total else 0.0
        print(
            f"{name:<16} rows={n_total:>5}  benign(0)={n_benign:>5}  attack(1)={n_attack:>5}  attack%={pct_attack:>5.2f}%"
        )

    print("\n=== Pairwise Cross-Split Overlap Check ===")
    raw_sets = {name: set(df["text"].astype(str)) for name, df in splits.items()}
    norm_sets = {name: set(df["text"].map(normalize_for_dedup)) for name, df in splits.items()}

    for a, b in combinations(splits.keys(), 2):
        raw_ov = len(raw_sets[a] & raw_sets[b])
        norm_ov = len(norm_sets[a] & norm_sets[b])
        print(f"{a:<16} vs {b:<16} -> exact_raw_overlap={raw_ov}, normalized_overlap={norm_ov}")
        if raw_ov != 0 or norm_ov != 0:
            raise AssertionError(f"Data leakage detected between {a} and {b}: raw={raw_ov}, norm={norm_ov}")

    return splits


if __name__ == "__main__":
    build_leakage_free_splits(random_state=42)
