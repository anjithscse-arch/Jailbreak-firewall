"""Build leak-free, cluster-stratified binary splits_v3 with capped synthetic data and reserved real-attack holdout.

Does NOT modify any existing data file, database, or model artifact.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from app.config import settings
from app.ml.build_splits_v2 import (
    _cluster_near_duplicates,
    _count_cross_split_near_dups,
    _parse_binary_label,
)
from app.ml.preprocessing import preprocess_for_ml

csv.field_size_limit(10_000_000)

REAL_INPUT_FILES = [
    "splits_v2/train.csv",
    "splits_v2/val.csv",
    "splits_v2/test_v2.csv",
    "splits_v2/legacy_test.csv",
    "splits/real_train.csv",
    "splits/real_val.csv",
    "splits/real_test.csv",
]
SYNTH_INPUT_FILE = "splits_v2/train.csv"
NEAR_DUP_THRESHOLD = 0.90
SHORT_LEN_THRESHOLD = 10


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _git_commit(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


def _word_set(norm_text: str) -> frozenset[str]:
    return frozenset(norm_text.split())


def _is_short_drop(norm_text: str, is_synthetic: bool, label: int, min_len: int = SHORT_LEN_THRESHOLD) -> bool:
    """Drop rows with < min_len preprocessed chars UNLESS real benign (is_synthetic=False and label=0)."""
    if len(norm_text) >= min_len:
        return False
    return not ((not is_synthetic) and label == 0)


def _length_bucket(text_len: int) -> str:
    if text_len < 250:
        return "lt_250"
    if text_len < 1000:
        return "250_999"
    if text_len < 2500:
        return "1000_2499"
    return "ge_2500"


def _count_jaccard_pairs(
    sets_a: Sequence[frozenset[str]],
    sets_b: Sequence[frozenset[str]],
    threshold: float = NEAR_DUP_THRESHOLD,
) -> int:
    """Exact count of pairs (i, j) with |A_i & B_j| / |A_i | B_j| >= threshold using prefix filtering."""
    non_empty_b = [(j, s) for j, s in enumerate(sets_b) if s]
    if not non_empty_b:
        return 0

    df_tok: Counter[str] = Counter()
    for _, s in non_empty_b:
        df_tok.update(s)

    inv_idx: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
    b_map: Dict[int, frozenset[str]] = {}
    for j, s in non_empty_b:
        b_map[j] = s
        ordered = sorted(s, key=lambda t: (df_tok[t], t))
        # Prefix length: any set sharing >= ceil(threshold * |s|) tokens must hit at least one of the first
        # |s| - ceil(threshold * |s|) + 1 tokens.
        need = math.ceil(threshold * len(s))
        prefix_len = max(1, len(s) - need + 1)
        for tok in ordered[:prefix_len]:
            inv_idx[tok].append((j, len(s)))

    # Also handle empty-vs-empty? No, empty preprocessed texts are dropped before splitting.
    hits = 0
    for sa in sets_a:
        la = len(sa)
        if la == 0:
            continue
        min_lb = math.ceil(threshold * la)
        max_lb = math.floor(la / threshold) if threshold > 0 else 10**9
        candidates: Set[int] = set()
        for tok in sa:
            bucket = inv_idx.get(tok)
            if not bucket:
                continue
            for j, lb in bucket:
                if min_lb <= lb <= max_lb:
                    candidates.add(j)
        for j in candidates:
            sb = b_map[j]
            inter = len(sa & sb)
            if inter == 0:
                continue
            union = la + len(sb) - inter
            if inter / union >= threshold:
                hits += 1
    return hits


def _stratified_sample_indices(
    indices: Sequence[int],
    strata: Sequence[str],
    target_n: int,
    rng: random.Random,
) -> List[int]:
    """Deterministically sample target_n indices proportionally across strata."""
    if target_n <= 0 or not indices:
        return []
    if target_n >= len(indices):
        return list(indices)

    groups: Dict[str, List[int]] = defaultdict(list)
    for idx, st in zip(indices, strata):
        groups[st].append(idx)

    for st in sorted(groups):
        groups[st].sort()
        rng.shuffle(groups[st])

    total = len(indices)
    alloc: Dict[str, int] = {}
    remainders: List[Tuple[float, str]] = []
    assigned = 0
    for st in sorted(groups):
        exact = target_n * len(groups[st]) / total
        take = min(len(groups[st]), math.floor(exact))
        alloc[st] = take
        assigned += take
        remainders.append((exact - take, st))

    remainders.sort(key=lambda x: (-x[0], x[1]))
    leftover = target_n - assigned
    while leftover > 0:
        progressed = False
        for _, st in remainders:
            if alloc[st] < len(groups[st]):
                alloc[st] += 1
                leftover -= 1
                progressed = True
                if leftover == 0:
                    break
        if not progressed:
            break

    chosen: List[int] = []
    for st in sorted(groups):
        chosen.extend(groups[st][: alloc[st]])
    return chosen


def _parse_bool(val: Any) -> bool:
    return str(val).strip().lower() in {"true", "1", "1.0", "yes"}


def _read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _file_summary(df: pd.DataFrame) -> Dict[str, Any]:
    n = int(len(df))
    benign = int((df["label"] == 0).sum()) if n else 0
    attack = int((df["label"] == 1).sum()) if n else 0
    real_n = int((~df["is_synthetic"]).sum()) if (n and "is_synthetic" in df.columns) else n
    syn_n = int(df["is_synthetic"].sum()) if (n and "is_synthetic" in df.columns) else 0
    return {
        "rows": n,
        "benign": benign,
        "attack": attack,
        "pct_attack": round(attack / n * 100.0, 2) if n else 0.0,
        "real": real_n,
        "synthetic": syn_n,
        "clusters": int(df["cluster_id"].nunique()) if (n and "cluster_id" in df.columns) else 0,
    }


def _assign_70_10_20_splits(df_real: pd.DataFrame, random_state: int) -> np.ndarray:
    """Split real rows by cluster_id into 70% train / 10% val / 20% test using 10-fold StratifiedGroupKFold."""
    n_clusters = int(df_real["cluster_id"].nunique())
    n_splits = min(10, n_clusters)
    if n_splits < 3:
        raise ValueError(f"Need at least 3 clusters to form train/val/test splits (got {n_clusters}).")

    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    fold_split = np.empty(len(df_real), dtype=object)

    if n_splits == 10:
        for fold_idx, (_, test_idx) in enumerate(
            sgkf.split(df_real["norm"], df_real["label"], groups=df_real["cluster_id"])
        ):
            if fold_idx < 7:
                fold_split[test_idx] = "train"
            elif fold_idx == 7:
                fold_split[test_idx] = "val"
            else:
                fold_split[test_idx] = "test"
    else:
        # Small-fixture fallback preserving train > test >= val semantics.
        for fold_idx, (_, test_idx) in enumerate(
            sgkf.split(df_real["norm"], df_real["label"], groups=df_real["cluster_id"])
        ):
            if fold_idx == n_splits - 1:
                fold_split[test_idx] = "val"
            elif fold_idx == n_splits - 2:
                fold_split[test_idx] = "test"
            else:
                fold_split[test_idx] = "train"

    return fold_split


def _dedupe_with_conflict_drop(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Dedupe by norm text: keep first if all agree on label; drop ALL rows if labels conflict."""
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    order: List[str] = []
    empty_dropped = 0
    for r in rows:
        norm = r["norm"]
        if not norm:
            empty_dropped += 1
            continue
        if norm not in groups:
            order.append(norm)
        groups[norm].append(r)

    kept: List[Dict[str, Any]] = []
    deduped_extra = 0
    conflict_groups = 0
    conflict_rows = 0
    for norm in order:
        items = groups[norm]
        labels = {int(x["label"]) for x in items}
        if len(labels) > 1:
            conflict_groups += 1
            conflict_rows += len(items)
            continue
        kept.append(items[0])
        deduped_extra += len(items) - 1

    return kept, {
        "empty_dropped": empty_dropped,
        "deduped_extra_rows": deduped_extra,
        "conflict_norm_groups": conflict_groups,
        "conflict_rows_dropped": conflict_rows,
    }


def _filter_short_rows(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int], Dict[str, int]]:
    kept: List[Dict[str, Any]] = []
    dropped_by_group: Counter[str] = Counter()
    kept_short_by_group: Counter[str] = Counter()
    for r in rows:
        norm = r["norm"]
        if len(norm) < SHORT_LEN_THRESHOLD:
            key = f"label={r['label']}|is_synthetic={r['is_synthetic']}|source={r['source']}"
            if _is_short_drop(norm, bool(r["is_synthetic"]), int(r["label"])):
                dropped_by_group[key] += 1
                continue
            kept_short_by_group[key] += 1
        kept.append(r)
    return kept, dict(sorted(dropped_by_group.items())), dict(sorted(kept_short_by_group.items()))


def _word_jaccard_hits_against(
    cand_word_set: frozenset[str],
    ref_inv: Dict[str, List[Tuple[int, int]]],
    ref_sets: Sequence[frozenset[str]],
    threshold: float = NEAR_DUP_THRESHOLD,
) -> bool:
    la = len(cand_word_set)
    if la == 0:
        return False
    min_lb = math.ceil(threshold * la)
    max_lb = math.floor(la / threshold) if threshold > 0 else 10**9
    checked: Set[int] = set()
    for tok in cand_word_set:
        bucket = ref_inv.get(tok)
        if not bucket:
            continue
        for j, lb in bucket:
            if j in checked or not (min_lb <= lb <= max_lb):
                continue
            checked.add(j)
            sb = ref_sets[j]
            inter = len(cand_word_set & sb)
            if inter == 0:
                continue
            union = la + len(sb) - inter
            if inter / union >= threshold:
                return True
    return False


def _merge_word_jaccard_clusters(
    cluster_ids: List[int],
    norms: Sequence[str],
    threshold: float = NEAR_DUP_THRESHOLD,
) -> Tuple[List[int], int]:
    """Union clusters for any pair whose word-set Jaccard >= threshold (exact prefix filtering)."""
    word_sets = [_word_set(n) for n in norms]
    inv = _build_word_index(word_sets, threshold=threshold)
    n = len(cluster_ids)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> bool:
        ra, rb = find(a), find(b)
        if ra == rb:
            return False
        parent[rb] = ra
        return True

    # Group initial cluster ids into the same union-find components first.
    cid_first: Dict[int, int] = {}
    for i, cid in enumerate(cluster_ids):
        first = cid_first.get(cid)
        if first is None:
            cid_first[cid] = i
        else:
            union(first, i)

    merged_edges = 0
    for i, sa in enumerate(word_sets):
        la = len(sa)
        if la == 0:
            continue
        min_lb = math.ceil(threshold * la)
        max_lb = math.floor(la / threshold) if threshold > 0 else 10**9
        candidates: Set[int] = set()
        for tok in sa:
            bucket = inv.get(tok)
            if not bucket:
                continue
            for j, lb in bucket:
                if j > i and min_lb <= lb <= max_lb:
                    candidates.add(j)
        for j in candidates:
            sb = word_sets[j]
            inter = len(sa & sb)
            if inter == 0:
                continue
            union_sz = la + len(sb) - inter
            if inter / union_sz >= threshold:
                if union(i, j):
                    merged_edges += 1

    roots = [find(i) for i in range(n)]
    root_to_id: Dict[int, int] = {}
    out_cids: List[int] = []
    for r in roots:
        cid = root_to_id.get(r)
        if cid is None:
            cid = len(root_to_id)
            root_to_id[r] = cid
        out_cids.append(cid)
    return out_cids, merged_edges


def _build_word_index(sets: Sequence[frozenset[str]], threshold: float = NEAR_DUP_THRESHOLD) -> Dict[str, List[Tuple[int, int]]]:
    df_tok: Counter[str] = Counter()
    for s in sets:
        if s:
            df_tok.update(s)
    inv: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
    for j, s in enumerate(sets):
        if not s:
            continue
        ordered = sorted(s, key=lambda t: (df_tok[t], t))
        need = math.ceil(threshold * len(s))
        prefix_len = max(1, len(s) - need + 1)
        for tok in ordered[:prefix_len]:
            inv[tok].append((j, len(s)))
    return inv


def build_splits_v3(
    data_dir: Optional[Path] = None,
    out_dir: Optional[Path] = None,
    random_state: int = 42,
    synth_ratio: float = 1.0,
    reserve_count: int = 250,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build splits_v3 and multiclass_reserved_full.csv, write manifest.json, and assert zero leakage."""
    t0 = time.perf_counter()
    data_dir = Path(data_dir) if data_dir is not None else settings.DATA_DIR
    out_dir = Path(out_dir) if out_dir is not None else (data_dir / "splits_v3")
    repo_root = Path(repo_root) if repo_root is not None else settings.BASE_DIR.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    input_hashes: Dict[str, str] = {}
    real_candidates: List[Dict[str, Any]] = []
    synth_candidates: List[Dict[str, Any]] = []

    for rel in REAL_INPUT_FILES:
        p = data_dir / rel
        if not p.exists():
            continue
        input_hashes[rel] = _sha256_file(p)
        for r in _read_csv_rows(p):
            is_syn = _parse_bool(r.get("is_synthetic", "False"))
            if is_syn:
                continue
            txt = "" if r.get("text") is None else str(r["text"])
            lbl = _parse_binary_label(r.get("label"))
            if lbl is None:
                continue
            src = str(r.get("source", rel))
            real_candidates.append(
                {
                    "text": txt,
                    "norm": preprocess_for_ml(txt),
                    "label": int(lbl),
                    "source": src,
                    "is_synthetic": False,
                    "origin_file": rel,
                }
            )

    synth_path = data_dir / SYNTH_INPUT_FILE
    if synth_path.exists():
        input_hashes.setdefault(SYNTH_INPUT_FILE, _sha256_file(synth_path))
        for r in _read_csv_rows(synth_path):
            if not _parse_bool(r.get("is_synthetic", "False")):
                continue
            txt = "" if r.get("text") is None else str(r["text"])
            lbl = _parse_binary_label(r.get("label"))
            if lbl is None:
                continue
            synth_candidates.append(
                {
                    "text": txt,
                    "norm": preprocess_for_ml(txt),
                    "label": int(lbl),
                    "source": str(r.get("source", "synthetic")),
                    "is_synthetic": True,
                    "origin_file": SYNTH_INPUT_FILE,
                }
            )

    real_loaded_count = len(real_candidates)
    synth_loaded_count = len(synth_candidates)

    real_deduped, real_dedupe_stats = _dedupe_with_conflict_drop(real_candidates)
    real_filtered, real_short_dropped, real_short_kept = _filter_short_rows(real_deduped)

    # Dedupe synthetic rows and drop synthetic texts colliding with real pool.
    real_norms_set = {r["norm"] for r in real_filtered}
    synth_deduped, synth_dedupe_stats = _dedupe_with_conflict_drop(synth_candidates)
    synth_no_real_dup = [r for r in synth_deduped if r["norm"] not in real_norms_set]
    synth_removed_colliding_real = len(synth_deduped) - len(synth_no_real_dup)
    synth_filtered, synth_short_dropped, _ = _filter_short_rows(synth_no_real_dup)

    # Cluster REAL + SYNTH pool using build_splits_v2._cluster_near_duplicates, then merge word-Jaccard >= 0.90 edges.
    all_norms = [r["norm"] for r in real_filtered] + [r["norm"] for r in synth_filtered]
    char_cluster_ids, empty_5gram_rows, X_all = _cluster_near_duplicates(all_norms, threshold=NEAR_DUP_THRESHOLD)
    all_cluster_ids, jaccard_merged_edges = _merge_word_jaccard_clusters(
        char_cluster_ids, all_norms, threshold=NEAR_DUP_THRESHOLD
    )

    n_real = len(real_filtered)
    df_real = pd.DataFrame(real_filtered).reset_index(drop=True)
    df_real["pool_idx"] = np.arange(n_real)
    df_real["cluster_id"] = all_cluster_ids[:n_real]
    df_real["length_bucket"] = [_length_bucket(len(t)) for t in df_real["text"]]

    df_synth = pd.DataFrame(synth_filtered).reset_index(drop=True)
    if len(df_synth) > 0:
        df_synth["pool_idx"] = np.arange(n_real, n_real + len(df_synth))
        df_synth["cluster_id"] = all_cluster_ids[n_real:]

    # Reserve real attack rows BEFORE splitting (stratified by length bucket, seed=random_state).
    rng = random.Random(random_state)
    attack_indices = df_real.index[df_real["label"] == 1].tolist()
    reserved_cluster_mates_dropped = 0
    if reserve_count > 0 and attack_indices:
        target_res = min(int(reserve_count), len(attack_indices))
        attack_strata = [str(df_real.at[i, "length_bucket"]) for i in attack_indices]
        chosen_res_idx = _stratified_sample_indices(attack_indices, attack_strata, target_res, rng)
        df_reserved = df_real.loc[chosen_res_idx].copy().sort_index().reset_index(drop=True)
        reserved_cids = set(df_reserved["cluster_id"].tolist())

        # Remove reserved rows AND any cluster-mates so reserved has 0 cluster/near-dup overlap with train/val/test.
        reserved_norm_set = set(df_reserved["norm"].tolist())
        reserved_word_sets = [_word_set(n) for n in df_reserved["norm"].tolist()]
        reserved_word_inv = _build_word_index(reserved_word_sets, threshold=NEAR_DUP_THRESHOLD)

        keep_mask = ~df_real["cluster_id"].isin(reserved_cids)
        mate_mask = df_real["cluster_id"].isin(reserved_cids) & (~df_real.index.isin(chosen_res_idx))
        # Also drop any remaining real row with word-Jaccard >= 0.90 against a reserved row.
        jaccard_res_drops = 0
        for idx in df_real.index[keep_mask].tolist():
            if _word_jaccard_hits_against(_word_set(df_real.at[idx, "norm"]), reserved_word_inv, reserved_word_sets, NEAR_DUP_THRESHOLD):
                keep_mask.at[idx] = False
                jaccard_res_drops += 1
        reserved_cluster_mates_dropped = int(mate_mask.sum()) + jaccard_res_drops
        df_real_split_pool = df_real[keep_mask].copy().reset_index(drop=True)
    else:
        df_reserved = df_real.iloc[0:0].copy()
        reserved_cids = set()
        reserved_norm_set = set()
        reserved_word_sets = []
        reserved_word_inv = {}
        df_real_split_pool = df_real.copy().reset_index(drop=True)

    # Split remaining real pool BY CLUSTER into 70/10/20 stratified by label.
    df_real_split_pool["target_split"] = _assign_70_10_20_splits(df_real_split_pool, random_state=random_state)
    df_train_real = df_real_split_pool[df_real_split_pool["target_split"] == "train"].copy().reset_index(drop=True)
    df_val = df_real_split_pool[df_real_split_pool["target_split"] == "val"].copy().reset_index(drop=True)
    df_test = df_real_split_pool[df_real_split_pool["target_split"] == "test"].copy().reset_index(drop=True)

    # Filter synthetic rows against val, test, AND reserved (exact norm, cluster, and word-Jaccard >= 0.90).
    non_train_cids = reserved_cids | set(df_val["cluster_id"].tolist()) | set(df_test["cluster_id"].tolist())
    non_train_norms = (
        reserved_norm_set
        | set(df_val["norm"].tolist())
        | set(df_test["norm"].tolist())
    )
    non_train_wsets = (
        reserved_word_sets
        + [_word_set(n) for n in df_val["norm"].tolist()]
        + [_word_set(n) for n in df_test["norm"].tolist()]
    )
    non_train_winv = _build_word_index(non_train_wsets, threshold=NEAR_DUP_THRESHOLD)

    synth_dropped_cluster_or_exact = 0
    synth_dropped_jaccard = 0
    kept_synth_indices: List[int] = []
    if len(df_synth) > 0:
        for idx, row in df_synth.iterrows():
            if row["cluster_id"] in non_train_cids or row["norm"] in non_train_norms:
                synth_dropped_cluster_or_exact += 1
                continue
            if _word_jaccard_hits_against(_word_set(row["norm"]), non_train_winv, non_train_wsets, NEAR_DUP_THRESHOLD):
                synth_dropped_jaccard += 1
                continue
            kept_synth_indices.append(int(idx))

    df_synth_clean = df_synth.loc[kept_synth_indices].copy().reset_index(drop=True)

    # Cap synthetic attacks at synth_ratio * real_train attacks, stratified by source.
    real_train_attacks = int((df_train_real["label"] == 1).sum())
    synth_attack_cap = int(math.floor(float(synth_ratio) * real_train_attacks))
    if len(df_synth_clean) > 0:
        df_syn_att = df_synth_clean[df_synth_clean["label"] == 1].copy().reset_index(drop=True)
        df_syn_ben = df_synth_clean[df_synth_clean["label"] == 0].copy().reset_index(drop=True)
        chosen_syn_att = _stratified_sample_indices(
            list(range(len(df_syn_att))),
            df_syn_att["source"].astype(str).tolist(),
            synth_attack_cap,
            random.Random(random_state),
        )
        df_syn_att_capped = df_syn_att.loc[chosen_syn_att].copy().reset_index(drop=True)
        df_synth_final = pd.concat([df_syn_ben, df_syn_att_capped], ignore_index=True)
        synth_attacks_available = int(len(df_syn_att))
        synth_attacks_kept = int(len(df_syn_att_capped))
        synth_benign_kept = int(len(df_syn_ben))
    else:
        df_synth_final = df_synth_clean.copy()
        synth_attacks_available = 0
        synth_attacks_kept = 0
        synth_benign_kept = 0

    df_train_real_plus_synth = pd.concat([df_train_real, df_synth_final], ignore_index=True)

    # Write output CSVs.
    out_cols = ["text", "label", "source", "is_synthetic", "cluster_id"]
    split_frames: Dict[str, pd.DataFrame] = {
        "train_real": df_train_real,
        "train_real_plus_synth": df_train_real_plus_synth,
        "val": df_val,
        "test": df_test,
    }
    for name, frame in split_frames.items():
        frame[out_cols].to_csv(out_dir / f"{name}.csv", index=False)

    # Write reserved real attack rows for multiclass review scaffold.
    if len(df_reserved) > 0:
        res_out = pd.DataFrame(
            {
                "row_id": [f"MC-{i+1:04d}" for i in range(len(df_reserved))],
                "text": df_reserved["text"].tolist(),
                "source": df_reserved["source"].tolist(),
                "length_bucket": df_reserved["length_bucket"].tolist(),
                "cluster_id": df_reserved["cluster_id"].tolist(),
            }
        )
    else:
        res_out = pd.DataFrame(columns=["row_id", "text", "source", "length_bucket", "cluster_id"])
    res_out.to_csv(out_dir / "multiclass_reserved_full.csv", index=False)

    # Overlap report (MUST all be 0).
    check_frames: Dict[str, pd.DataFrame] = {
        "train_real_plus_synth": df_train_real_plus_synth,
        "val": df_val,
        "test": df_test,
    }
    if len(df_reserved) > 0:
        check_frames["reserved"] = df_reserved

    raw_sets = {k: set(v["text"].astype(str).tolist()) for k, v in check_frames.items()}
    norm_sets = {k: set(v["norm"].astype(str).tolist()) for k, v in check_frames.items()}
    cid_sets = {k: set(v["cluster_id"].tolist()) for k, v in check_frames.items()}
    word_sets = {k: [_word_set(n) for n in v["norm"].astype(str).tolist()] for k, v in check_frames.items()}
    vec_map = {k: X_all[v["pool_idx"].to_numpy(dtype=int)] for k, v in check_frames.items()}

    overlap_report: List[Dict[str, Any]] = []
    any_leak = False
    pair_list = list(combinations(["train_real_plus_synth", "val", "test"], 2))
    if "reserved" in check_frames:
        pair_list.extend([("reserved", target) for target in ["train_real_plus_synth", "val", "test"]])

    for a, b in pair_list:
        raw_ov = len(raw_sets[a] & raw_sets[b])
        norm_ov = len(norm_sets[a] & norm_sets[b])
        cid_ov = len(cid_sets[a] & cid_sets[b])
        jac_ov = _count_jaccard_pairs(word_sets[a], word_sets[b], threshold=NEAR_DUP_THRESHOLD)
        cos_ov = _count_cross_split_near_dups(vec_map[a], vec_map[b], threshold=NEAR_DUP_THRESHOLD) if (
            vec_map[a].shape[0] > 0 and vec_map[b].shape[0] > 0
        ) else 0
        overlap_report.append(
            {
                "left": a,
                "right": b,
                "raw_exact": raw_ov,
                "norm_exact": norm_ov,
                "cluster_overlap": cid_ov,
                "word_jaccard_0_90": jac_ov,
                "char5_cosine_0_90": cos_ov,
            }
        )
        if any(x != 0 for x in (raw_ov, norm_ov, cid_ov, jac_ov, cos_ov)):
            any_leak = True

    manifest: Dict[str, Any] = {
        "seed": random_state,
        "synth_ratio": synth_ratio,
        "thresholds": {
            "near_dup_char5_cosine": NEAR_DUP_THRESHOLD,
            "near_dup_word_jaccard": NEAR_DUP_THRESHOLD,
            "short_len_chars": SHORT_LEN_THRESHOLD,
        },
        "git_commit": _git_commit(repo_root),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "input_file_hashes": input_hashes,
        "pooling_stats": {
            "real_loaded": real_loaded_count,
            "real_dedupe": real_dedupe_stats,
            "real_short_dropped_by_group": real_short_dropped,
            "real_short_kept_by_group": real_short_kept,
            "real_after_filters": n_real,
            "synth_loaded": synth_loaded_count,
            "synth_dedupe": synth_dedupe_stats,
            "synth_removed_colliding_real": synth_removed_colliding_real,
            "synth_short_dropped_by_group": synth_short_dropped,
            "synth_after_filters": int(len(df_synth)),
            "synth_dropped_cluster_or_exact_vs_non_train": synth_dropped_cluster_or_exact,
            "synth_dropped_jaccard_vs_non_train": synth_dropped_jaccard,
            "synth_attacks_available": synth_attacks_available,
            "synth_attack_cap": synth_attack_cap,
            "synth_attacks_kept": synth_attacks_kept,
            "synth_benign_kept": synth_benign_kept,
            "empty_5gram_rows": empty_5gram_rows,
            "jaccard_merged_cluster_edges": jaccard_merged_edges,
        },
        "reserved_multiclass": {
            "requested": reserve_count,
            "reserved_rows": int(len(df_reserved)),
            "cluster_mates_dropped": reserved_cluster_mates_dropped,
            "length_buckets": dict(sorted(Counter(df_reserved["length_bucket"].tolist()).items())) if len(df_reserved) else {},
        },
        "files": {name: _file_summary(frame) for name, frame in split_frames.items()},
        "overlap_report": overlap_report,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("=== splits_v3 Summary ===")
    for name, stats in manifest["files"].items():
        print(
            f"{name:<22} rows={stats['rows']:>6}  benign={stats['benign']:>5}  attack={stats['attack']:>5} "
            f"({stats['pct_attack']:>5.2f}%)  real={stats['real']:>5}  synth={stats['synthetic']:>5}  clusters={stats['clusters']:>5}"
        )
    print(f"reserved_multiclass    rows={len(df_reserved):>6}  cluster_mates_dropped={reserved_cluster_mates_dropped}")
    print("\n=== splits_v3 Overlap Report ===")
    for row in overlap_report:
        print(
            f"{row['left']:<22} vs {row['right']:<22} -> "
            f"raw_exact={row['raw_exact']}, norm_exact={row['norm_exact']}, "
            f"cluster_overlap={row['cluster_overlap']}, word_jaccard_0.90={row['word_jaccard_0_90']}, "
            f"char5_cosine_0.90={row['char5_cosine_0_90']}"
        )

    if any_leak:
        raise SystemExit("ERROR: Non-zero overlap detected in splits_v3 overlap report!")

    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build leak-free splits_v3 dataset.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--synth-ratio", type=float, default=1.0)
    parser.add_argument("--reserve-count", type=int, default=250)
    args = parser.parse_args()
    build_splits_v3(
        random_state=args.seed,
        synth_ratio=args.synth_ratio,
        reserve_count=args.reserve_count,
    )


if __name__ == "__main__":
    main()
