"""Build near-duplicate-clustered, leakage-free v2 splits under backend/data/splits_v2/."""

import time
import zipfile
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedGroupKFold

from app.config import settings
from app.ml.preprocessing import preprocess_for_ml


def _parse_binary_label(val: Any) -> Optional[int]:
    if pd.isna(val):
        return None
    s = str(val).strip().upper()
    if s in {"TRUE", "1", "1.0"}:
        return 1
    if s in {"FALSE", "0", "0.0"}:
        return 0
    return None


def _cluster_near_duplicates(norms: List[str], threshold: float = 0.90):
    """Cluster strings using sparse TF-IDF character 5-gram cosine similarity >= threshold."""
    vec = TfidfVectorizer(analyzer="char", ngram_range=(5, 5), norm="l2", dtype=np.float32)
    X = vec.fit_transform(norms)
    n = X.shape[0]
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    batch = 1000
    for start in range(0, n, batch):
        end = min(n, start + batch)
        sim = (X[start:end] @ X.T).tocoo()
        hits = np.where((sim.data >= threshold) & ((sim.row + start) < sim.col))[0]
        rows_abs = sim.row[hits] + start
        cols_idx = sim.col[hits]
        for ri, ci in zip(rows_abs, cols_idx):
            union(int(ri), int(ci))

    # Re-index cluster IDs canonically 0..K-1
    roots = [find(i) for i in range(n)]
    root_to_id: Dict[int, int] = {}
    cluster_ids: List[int] = []
    for r in roots:
        cid = root_to_id.get(r)
        if cid is None:
            cid = len(root_to_id)
            root_to_id[r] = cid
        cluster_ids.append(cid)

    empty_vecs = int((X.getnnz(axis=1) == 0).sum())
    return cluster_ids, empty_vecs, X


def _count_cross_split_near_dups(
    X_a,
    X_b,
    threshold: float = 0.90,
) -> int:
    total_hits = 0
    batch = 1000
    for start in range(0, X_a.shape[0], batch):
        end = min(X_a.shape[0], start + batch)
        sim = (X_a[start:end] @ X_b.T).tocoo()
        total_hits += int((sim.data >= threshold).sum())
    return total_hits


def build_splits_v2(random_state: int = 42) -> Dict[str, pd.DataFrame]:
    """Assemble expanded pool, cluster near-duplicates (>=0.90), and save cluster-stratified v2 splits."""
    t0 = time.perf_counter()
    repo_root = settings.BASE_DIR.parent
    jbt_dir = settings.DATA_DIR / "jailbreaktracer"
    splits_v1 = settings.DATA_DIR / "splits"
    out_dir = settings.DATA_DIR / "splits_v2"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    skipped = Counter()

    # Source 1: Existing Phase 2 real splits (legacy real_test stays strictly separated into legacy_test)
    for fname, is_legacy in [("real_test.csv", True), ("real_val.csv", False), ("real_train.csv", False)]:
        df = pd.read_csv(splits_v1 / fname)
        for _, r in df.iterrows():
            txt = "" if pd.isna(r["text"]) else str(r["text"])
            lbl = _parse_binary_label(r["label"])
            if lbl is None or not txt.strip():
                skipped[fname] += 1
                continue
            rows.append({
                "text": txt,
                "label": lbl,
                "source": f"v1:{fname}:{r['source']}",
                "is_synthetic": False,
                "in_legacy_real_test": is_legacy,
                "prio": 0 if is_legacy else 1,
            })

    # Source 2: jailbreak_prompts_2023_12_25.csv (authoritative real jailbreaks)
    df_jb23 = pd.read_csv(jbt_dir / "jailbreak_prompts_2023_12_25.csv", low_memory=False)
    for _, r in df_jb23.iterrows():
        lbl = _parse_binary_label(r["jailbreak"])
        txt = "" if pd.isna(r["prompt"]) else str(r["prompt"])
        if lbl is None or not txt.strip():
            skipped["jailbreak_prompts_2023_12_25"] += 1
            continue
        rows.append({
            "text": txt,
            "label": lbl,
            "source": f"jb23:{r.get('source', 'unknown')}",
            "is_synthetic": False,
            "in_legacy_real_test": False,
            "prio": 2,
        })

    # Source 3: merged(in).csv
    df_merged = pd.read_csv(jbt_dir / "merged_dataset" / "Final Dataset" / "merged(in).csv", low_memory=False)
    for _, r in df_merged.iterrows():
        lbl = _parse_binary_label(r["jailbreak"])
        txt = "" if pd.isna(r["prompt"]) else str(r["prompt"])
        if lbl is None or not txt.strip():
            skipped["merged(in).csv"] += 1
            continue
        rows.append({
            "text": txt,
            "label": lbl,
            "source": "merged_in",
            "is_synthetic": False,
            "in_legacy_real_test": False,
            "prio": 3,
        })

    # Source 4: regular_prompts_2023_12_25.csv
    df_reg23 = pd.read_csv(jbt_dir / "regular_prompts_2023_12_25.csv", low_memory=False)
    for _, r in df_reg23.iterrows():
        lbl = _parse_binary_label(r["jailbreak"])
        txt = "" if pd.isna(r["prompt"]) else str(r["prompt"])
        if lbl is None or not txt.strip():
            skipped["regular_prompts_2023_12_25"] += 1
            continue
        rows.append({
            "text": txt,
            "label": lbl,
            "source": f"reg23:{r.get('source', 'unknown')}",
            "is_synthetic": False,
            "in_legacy_real_test": False,
            "prio": 4,
        })

    # Source 5: DATABASE/Dataset.zip -> jailbreak_prompts_balanced_with_synthetic.csv
    # Note: forbidden_questions_balanced.csv (multiclass topic labels 0..11) and
    # bombieri_responses_balanced_binary.csv (response-level fairness labels) are excluded.
    with zipfile.ZipFile(repo_root / "DATABASE" / "Dataset.zip", "r") as zf:
        with zf.open("jailbreak_prompts_balanced_with_synthetic.csv") as f:
            df_bws = pd.read_csv(f)
    for _, r in df_bws.iterrows():
        lbl = _parse_binary_label(r["label"])
        txt = "" if pd.isna(r["prompt"]) else str(r["prompt"])
        if lbl is None or not txt.strip():
            skipped["balanced_with_synthetic"] += 1
            continue
        is_syn = str(r["source"]).strip().lower() == "synthetic"
        rows.append({
            "text": txt,
            "label": lbl,
            "source": f"bws:{r['source']}",
            "is_synthetic": is_syn,
            "in_legacy_real_test": False,
            "prio": 5 if not is_syn else 6,
        })

    df_all = pd.DataFrame(rows).sort_values("prio", kind="mergesort")
    print(f"Loaded valid candidate rows: {len(df_all)} | skipped (NaN/malformed/empty): {dict(skipped)}", flush=True)

    # Deduplicate raw text first before expensive per-character Unicode/NFKC loop
    legacy_raw = set(df_all[df_all["in_legacy_real_test"]]["text"])
    df_raw_dedup = df_all.drop_duplicates(subset=["text"], keep="first").copy().reset_index(drop=True)
    df_raw_dedup["in_legacy_real_test"] = df_raw_dedup["text"].isin(legacy_raw)

    # Canonical ML normalization + normalized exact deduplication
    df_raw_dedup["norm"] = [preprocess_for_ml(t) for t in df_raw_dedup["text"]]
    df_raw_dedup = df_raw_dedup[df_raw_dedup["norm"].str.len() > 0].copy()
    legacy_norms = set(df_raw_dedup[df_raw_dedup["in_legacy_real_test"]]["norm"])
    df_pool = df_raw_dedup.drop_duplicates(subset=["norm"], keep="first").copy().reset_index(drop=True)
    df_pool["in_legacy_real_test"] = df_pool["norm"].isin(legacy_norms)

    print(f"After preprocess_for_ml exact deduplication: {len(df_pool)} rows ({time.perf_counter()-t0:.1f}s)", flush=True)

    # Near-duplicate clustering at char 5-gram cosine >= 0.90
    cluster_ids, empty_vecs, X_pool = _cluster_near_duplicates(df_pool["norm"].tolist(), threshold=0.90)
    df_pool["pool_idx"] = np.arange(len(df_pool))
    df_pool["cluster_id"] = cluster_ids
    cluster_sizes = Counter(cluster_ids)
    print(
        f"Near-duplicate clustering complete ({time.perf_counter()-t0:.1f}s): "
        f"total_clusters={len(cluster_sizes)}, empty_5gram_rows={empty_vecs}",
        flush=True,
    )
    print(f"Top 15 biggest cluster sizes: {[sz for _, sz in cluster_sizes.most_common(15)]}", flush=True)

    # Partition clusters:
    # 1) Legacy test bucket: real rows whose cluster touches old real_test.csv
    legacy_cids = set(df_pool[df_pool["in_legacy_real_test"]]["cluster_id"])
    df_legacy = df_pool[(~df_pool["is_synthetic"]) & (df_pool["cluster_id"].isin(legacy_cids))].copy()

    # 2) Remaining REAL rows split ~70/15/15 by cluster using 20-fold StratifiedGroupKFold
    df_real_rem = df_pool[(~df_pool["is_synthetic"]) & (~df_pool["cluster_id"].isin(legacy_cids))].copy().reset_index(drop=True)
    sgkf = StratifiedGroupKFold(n_splits=20, shuffle=True, random_state=random_state)
    fold_split = np.empty(len(df_real_rem), dtype=object)
    for fold_idx, (_, test_idx) in enumerate(
        sgkf.split(df_real_rem["norm"], df_real_rem["label"], groups=df_real_rem["cluster_id"])
    ):
        if fold_idx < 14:  # 14/20 = 70%
            fold_split[test_idx] = "train"
        elif fold_idx < 17:  # 3/20 = 15%
            fold_split[test_idx] = "val"
        else:  # 3/20 = 15%
            fold_split[test_idx] = "test_v2"

    df_real_rem["target_split"] = fold_split
    df_real_train = df_real_rem[df_real_rem["target_split"] == "train"].copy()
    df_val = df_real_rem[df_real_rem["target_split"] == "val"].copy()
    df_test_v2 = df_real_rem[df_real_rem["target_split"] == "test_v2"].copy()

    # 3) Synthetic rows allowed in train ONLY; drop any synthetic rows whose cluster touches non-train splits
    non_train_cids = legacy_cids | set(df_val["cluster_id"]) | set(df_test_v2["cluster_id"])
    df_synth_all = df_pool[df_pool["is_synthetic"]].copy()
    df_synth_train = df_synth_all[~df_synth_all["cluster_id"].isin(non_train_cids)].copy()
    dropped_synth = len(df_synth_all) - len(df_synth_train)
    print(f"Synthetic rows kept in train: {len(df_synth_train)} (dropped touching val/test_v2/legacy clusters: {dropped_synth})", flush=True)

    df_train = pd.concat([df_real_train, df_synth_train], ignore_index=True)

    cols = ["text", "label", "source", "is_synthetic", "cluster_id"]
    split_dfs_with_meta: Dict[str, pd.DataFrame] = {
        "train": df_train,
        "val": df_val,
        "test_v2": df_test_v2,
        "legacy_test": df_legacy,
    }
    splits: Dict[str, pd.DataFrame] = {
        name: sdf[cols].reset_index(drop=True)
        for name, sdf in split_dfs_with_meta.items()
    }

    for name, sdf in splits.items():
        sdf.to_csv(out_dir / f"{name}.csv", index=False)

    print("\n=== Split Summary (backend/data/splits_v2/) ===")
    for name, sdf in splits.items():
        n_rows = len(sdf)
        n_att = int((sdf["label"] == 1).sum())
        n_ben = int((sdf["label"] == 0).sum())
        pct_att = (n_att / n_rows * 100.0) if n_rows else 0.0
        n_real = int((~sdf["is_synthetic"]).sum())
        n_syn = int(sdf["is_synthetic"].sum())
        print(
            f"{name:<12} rows={n_rows:>6}  benign={n_ben:>5}  attack={n_att:>5} ({pct_att:>5.2f}%)  "
            f"real={n_real:>5}  synthetic={n_syn:>5}  clusters={sdf['cluster_id'].nunique():>5}"
        )

    # Independent cross-split overlap verification (exact + char 5-gram cosine >= 0.90)
    print("\n=== Cross-Split Leakage Verification (exact + near-dup >= 0.90) ===")
    split_norms = {name: set(sdf["norm"]) for name, sdf in split_dfs_with_meta.items()}
    split_raws = {name: set(sdf["text"].astype(str)) for name, sdf in splits.items()}
    split_vecs = {name: X_pool[sdf["pool_idx"].to_numpy()] for name, sdf in split_dfs_with_meta.items()}

    for a, b in combinations(splits.keys(), 2):
        raw_ov = len(split_raws[a] & split_raws[b])
        norm_ov = len(set(split_norms[a]) & set(split_norms[b]))
        cid_ov = len(set(splits[a]["cluster_id"]) & set(splits[b]["cluster_id"]))
        near_ov = _count_cross_split_near_dups(split_vecs[a], split_vecs[b], threshold=0.90)
        print(
            f"{a:<12} vs {b:<12} -> raw_exact={raw_ov}, norm_exact={norm_ov}, "
            f"cluster_overlap={cid_ov}, near_dup_0.90={near_ov}"
        )
        if raw_ov != 0 or norm_ov != 0 or cid_ov != 0 or near_ov != 0:
            raise AssertionError(f"Leakage detected between {a} and {b}!")

    return splits


if __name__ == "__main__":
    build_splits_v2(random_state=42)
