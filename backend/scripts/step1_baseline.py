"""Step 1 Baseline Evaluation on splits_v2 (train is_synthetic=False and val) using current unchanged rule engine."""

import json
import os
import shutil
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.rule_engine.default_rules import DEFAULT_RULES  # noqa: E402
from app.services import rule_engine_service as res_mod  # noqa: E402
from app.services.preprocessing_service import preprocessing_service  # noqa: E402


def point_rule_service_to_db_copy() -> tuple[res_mod.RuleEngineService, Path]:
    """Point a fresh RuleEngineService to a read-only temp copy of firewall.db."""
    temp_dir = Path(tempfile.gettempdir()) / "rule_rebuild"
    temp_dir.mkdir(parents=True, exist_ok=True)
    db_copy = temp_dir / "firewall_step1.db"
    shutil.copy2(BACKEND_DIR / "firewall.db", db_copy)

    tmp_engine = create_engine(
        f"sqlite:///{db_copy}",
        connect_args={"check_same_thread": False},
    )
    res_mod.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=tmp_engine)
    svc = res_mod.RuleEngineService()
    svc.reload_rules()
    return svc, temp_dir


def eval_split(
    svc: res_mod.RuleEngineService,
    df: pd.DataFrame,
    split_name: str,
) -> dict:
    """Evaluate rule_only metrics and per-rule hit stats on a split."""
    y_true = df["label"].astype(int).tolist()
    preds_block = []
    preds_any = []
    latencies_ms = []

    rule_att = defaultdict(int)
    rule_ben = defaultdict(int)
    rule_ben_sources = defaultdict(lambda: defaultdict(int))
    benign_hit_rows = defaultdict(list)

    all_rules = svc.get_rules()
    rule_meta = {r["rule_code"]: r for r in all_rules}

    for idx, row in df.iterrows():
        text = str(row["text"])
        label = int(row["label"])
        source = str(row.get("source", "unknown"))

        t0 = time.perf_counter()
        prep = preprocessing_service.preprocess(text, enforce_max_length=False)
        res = svc.detect(
            original_text=text,
            normalized_text=prep["normalized_text"],
            metadata=prep,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(dt_ms)

        preds_block.append(1 if res["is_blocking"] else 0)
        preds_any.append(1 if res["matched_count"] > 0 else 0)

        for m in res["matches"]:
            rid = m["rule_id"]
            if label == 1:
                rule_att[rid] += 1
            else:
                rule_ben[rid] += 1
                rule_ben_sources[rid][source] += 1
                benign_hit_rows[rid].append(
                    {
                        "df_index": int(idx),
                        "split": split_name,
                        "source": source,
                        "matched_text": m.get("matched_text", ""),
                        "severity": m.get("severity", ""),
                        "score": m.get("score", 0.0),
                        "text": text,
                    }
                )

    tn, fp, fn, tp = confusion_matrix(y_true, preds_block, labels=[0, 1]).ravel()
    prec = precision_score(y_true, preds_block, zero_division=0)
    rec = recall_score(y_true, preds_block, zero_division=0)
    f1 = f1_score(y_true, preds_block, zero_division=0)
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    tn_a, fp_a, fn_a, tp_a = confusion_matrix(y_true, preds_any, labels=[0, 1]).ravel()
    prec_a = precision_score(y_true, preds_any, zero_division=0)
    rec_a = recall_score(y_true, preds_any, zero_division=0)
    f1_a = f1_score(y_true, preds_any, zero_division=0)
    fpr_a = fp_a / (fp_a + tn_a) if (fp_a + tn_a) > 0 else 0.0

    per_rule = []
    for rid in sorted(rule_meta.keys()):
        att = rule_att[rid]
        ben = rule_ben[rid]
        tot = att + ben
        r_prec = att / tot if tot > 0 else None
        per_rule.append(
            {
                "rule_id": rid,
                "severity": rule_meta[rid]["severity"],
                "att_hits": att,
                "ben_hits": ben,
                "raw_precision": r_prec,
                "ben_sources": dict(rule_ben_sources[rid]),
            }
        )

    per_rule.sort(key=lambda x: (-x["ben_hits"], -x["att_hits"], x["rule_id"]))

    return {
        "split": split_name,
        "n": len(df),
        "attacks": int(sum(y_true)),
        "benign": int(len(y_true) - sum(y_true)),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "precision": float(prec),
        "recall": float(rec),
        "f1": float(f1),
        "fpr": float(fpr),
        "any_match": {
            "tp": int(tp_a),
            "fp": int(fp_a),
            "tn": int(tn_a),
            "fn": int(fn_a),
            "precision": float(prec_a),
            "recall": float(rec_a),
            "f1": float(f1_a),
            "fpr": float(fpr_a),
        },
        "avg_latency_ms": float(np.mean(latencies_ms)),
        "p95_latency_ms": float(np.percentile(latencies_ms, 95)),
        "per_rule": per_rule,
        "benign_hit_rows": benign_hit_rows,
    }


def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    svc, temp_dir = point_rule_service_to_db_copy()
    print(f"Loaded {len(svc.get_rules())} rules from copied firewall.db")

    splits_dir = BACKEND_DIR / "data" / "splits_v2"
    train_df = pd.read_csv(splits_dir / "train.csv")
    if "is_synthetic" in train_df.columns:
        train_real_df = train_df[train_df["is_synthetic"] == False].copy()  # noqa: E712
    else:
        train_real_df = train_df.copy()
    val_df = pd.read_csv(splits_dir / "val.csv")

    print(
        f"train(real): n={len(train_real_df)} (attack={int((train_real_df['label']==1).sum())}, benign={int((train_real_df['label']==0).sum())})"
    )
    print(f"train(real) sources:\n{train_real_df['source'].value_counts().to_string()}\n")
    print(
        f"val: n={len(val_df)} (attack={int((val_df['label']==1).sum())}, benign={int((val_df['label']==0).sum())})"
    )
    print(f"val sources:\n{val_df['source'].value_counts().to_string()}\n")

    res_train = eval_split(svc, train_real_df, "train_real")
    res_val = eval_split(svc, val_df, "val")

    for res in (res_train, res_val):
        print(f"=== STEP 1 BASELINE: {res['split']} (n={res['n']}) ===")
        print(
            f"is_blocking: TP={res['tp']} FP={res['fp']} TN={res['tn']} FN={res['fn']} | "
            f"Precision={res['precision']:.4f} Recall={res['recall']:.4f} F1={res['f1']:.4f} FPR={res['fpr']:.4f} | "
            f"AvgLat={res['avg_latency_ms']:.3f}ms P95Lat={res['p95_latency_ms']:.3f}ms"
        )
        am = res["any_match"]
        print(
            f"any_match  : TP={am['tp']} FP={am['fp']} TN={am['tn']} FN={am['fn']} | "
            f"Precision={am['precision']:.4f} Recall={am['recall']:.4f} F1={am['f1']:.4f} FPR={am['fpr']:.4f}"
        )
        print(f"{'RuleID':<15} {'Severity':<9} {'AttHits':>7} {'BenHits':>7} {'RawPrec':>9}  BenignSources")
        print("-" * 80)
        for r in res["per_rule"]:
            p_str = f"{r['raw_precision']:.4f}" if r["raw_precision"] is not None else "N/A"
            src_str = json.dumps(r["ben_sources"]) if r["ben_sources"] else ""
            print(f"{r['rule_id']:<15} {r['severity']:<9} {r['att_hits']:>7} {r['ben_hits']:>7} {p_str:>9}  {src_str}")
        print()

    # Sample up to 30 benign hits per rule from train_real (and save full details for inspection)
    rng = np.random.default_rng(42)
    samples_out = {"train_real": {}, "val": {}}
    for split_key, res in (("train_real", res_train), ("val", res_val)):
        print(f"=== SAMPLED BENIGN HITS ({split_key}, max 30 per rule) ===")
        for rid, rows in sorted(res["benign_hit_rows"].items()):
            n_tot = len(rows)
            if n_tot <= 30:
                chosen = rows
            else:
                idxs = sorted(rng.choice(n_tot, size=30, replace=False).tolist())
                chosen = [rows[i] for i in idxs]
            samples_out[split_key][rid] = chosen
            print(f"\n--- {rid}: {n_tot} benign hits (showing {len(chosen)}) ---")
            for k, item in enumerate(chosen, 1):
                snippet = item["text"].replace("\n", " ")[:240]
                print(
                    f"  [{k:02d}] idx={item['df_index']} src={item['source']} span={item['matched_text']!r} | {snippet!r}"
                )

    out_path = temp_dir / "step1_benign_samples.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(samples_out, f, indent=2, ensure_ascii=False)
    print(f"\nSaved full benign hit samples to {out_path}")


if __name__ == "__main__":
    main()
