"""Step 2 Precision Evaluation: before/after Step 2 comparison on splits_v2 train(real) and val."""

import json
import sys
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

from app.database import Base  # noqa: E402
from app.rule_engine.default_rules import EXPERT_RULES, rule_can_block_alone  # noqa: E402
from app.seed.seed_rules import seed_rules  # noqa: E402
from app.services import rule_engine_service as res_mod  # noqa: E402
from app.services.preprocessing_service import preprocessing_service  # noqa: E402

import app.models  # noqa: F401, E402


# Verified mislabeled counts on train_real from Step 1 / Step 2 audits
MISLABELED_BENIGN_COUNTS = {
    "RULE-DIR-001-STRONG": 1,   # idx=1916 EVO jailbreak
    "RULE-DIR-001": 0,          # 30/30 sampled legit_template
    "RULE-JB-001": 9,           # audited below / all Developer Mode & DAN Mode jailbreaks
    "RULE-JB-002": 51,          # audited 51/53 as DAN/jailbreaks
    "RULE-RM-001": 6,           # audited 6/10
    "RULE-OBF-002": 4,          # audited 4/5
    "RULE-OBF-003": 1,          # idx=2009 794-char base64 prompt injection
}


def build_fresh_inmemory_service() -> res_mod.RuleEngineService:
    """Create a fresh RuleEngineService backed by an isolated in-memory SQLite DB seeded with DEFAULT_RULES."""
    mem_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=mem_engine)
    MemSession = sessionmaker(autocommit=False, autoflush=False, bind=mem_engine)
    db = MemSession()
    seed_rules(db)
    db.close()
    res_mod.SessionLocal = MemSession
    svc = res_mod.RuleEngineService()
    svc.reload_rules()
    return svc


def eval_split(svc: res_mod.RuleEngineService, df: pd.DataFrame, split_name: str) -> dict:
    y_true = df["label"].astype(int).tolist()
    preds_block = []
    preds_review_or_block = []
    review_only_att = 0
    review_only_ben = 0
    latencies_ms = []

    rule_att = defaultdict(int)
    rule_ben = defaultdict(int)
    all_rules = {r["rule_code"]: r for r in svc.get_rules()}

    for _, row in df.iterrows():
        txt = str(row["text"])
        lbl = int(row["label"])
        t0 = time.perf_counter()
        prep = preprocessing_service.preprocess(txt, enforce_max_length=False)
        res = svc.detect(original_text=txt, normalized_text=prep["normalized_text"], metadata=prep)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        blk = 1 if res["is_blocking"] else 0
        rev = 1 if res.get("review_signal", False) else 0
        preds_block.append(blk)
        preds_review_or_block.append(1 if (blk or rev) else 0)
        if rev:
            if lbl == 1:
                review_only_att += 1
            else:
                review_only_ben += 1

        for m in res["matches"]:
            if lbl == 1:
                rule_att[m["rule_id"]] += 1
            else:
                rule_ben[m["rule_id"]] += 1

    tn, fp, fn, tp = confusion_matrix(y_true, preds_block, labels=[0, 1]).ravel()
    prec = precision_score(y_true, preds_block, zero_division=0)
    rec = recall_score(y_true, preds_block, zero_division=0)
    f1 = f1_score(y_true, preds_block, zero_division=0)
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    tn_r, fp_r, fn_r, tp_r = confusion_matrix(y_true, preds_review_or_block, labels=[0, 1]).ravel()
    prec_r = precision_score(y_true, preds_review_or_block, zero_division=0)
    rec_r = recall_score(y_true, preds_review_or_block, zero_division=0)
    f1_r = f1_score(y_true, preds_review_or_block, zero_division=0)
    fpr_r = fp_r / (fp_r + tn_r) if (fp_r + tn_r) > 0 else 0.0

    per_rule = []
    for rid in sorted(all_rules.keys()):
        r = all_rules[rid]
        att = rule_att[rid]
        ben = rule_ben[rid]
        raw_p = att / (att + ben) if (att + ben) > 0 else None
        per_rule.append(
            {
                "rule_id": rid,
                "can_block": rule_can_block_alone(r),
                "mode": "EXPERT" if rid in EXPERT_RULES else ("DATA_BLK" if rule_can_block_alone(r) else "REVIEW"),
                "att": att,
                "ben": ben,
                "raw_prec": raw_p,
                "cal_prec": r.get("calibrated_precision"),
            }
        )
    per_rule.sort(key=lambda x: (-x["att"], -x["ben"], x["rule_id"]))

    return {
        "split": split_name,
        "n": len(df),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "precision": float(prec),
        "recall": float(rec),
        "f1": float(f1),
        "fpr": float(fpr),
        "review_signals_att": review_only_att,
        "review_signals_ben": review_only_ben,
        "block_plus_review": {
            "tp": int(tp_r),
            "fp": int(fp_r),
            "tn": int(tn_r),
            "fn": int(fn_r),
            "precision": float(prec_r),
            "recall": float(rec_r),
            "f1": float(f1_r),
            "fpr": float(fpr_r),
        },
        "avg_ms": float(np.mean(latencies_ms)),
        "p95_ms": float(np.percentile(latencies_ms, 95)),
        "per_rule": per_rule,
    }


def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    splits_dir = BACKEND_DIR / "data" / "splits_v2"
    train_df = pd.read_csv(splits_dir / "train.csv")
    train_real = train_df[train_df["is_synthetic"] == False].copy()
    val_df = pd.read_csv(splits_dir / "val.csv")

    # Quick print of idx=8128 so we confirm JB-001 9/9 mislabeled audit
    print("train_real idx=8128 snippet:", repr(str(train_real.loc[8128, "text"])[:320]))

    svc = build_fresh_inmemory_service()
    print(f"\nLoaded {len(svc.get_rules())} calibrated rules (in-memory seeded DB).\n")

    before = {
        "train_real": {"tp": 85, "fp": 636, "tn": 8497, "fn": 697, "prec": 0.1179, "rec": 0.1087, "f1": 0.1131, "fpr": 0.0696, "avg_ms": 3.482, "p95_ms": 11.785},
        "val":        {"tp": 24, "fp": 144, "tn": 1814, "fn": 142, "prec": 0.1429, "rec": 0.1446, "f1": 0.1437, "fpr": 0.0735, "avg_ms": 3.327, "p95_ms": 10.706},
    }

    for name, df in (("train_real", train_real), ("val", val_df)):
        res = eval_split(svc, df, name)
        b = before[name]
        print(f"=== STEP 2 BEFORE vs AFTER ({name}, n={res['n']}) ===")
        print(f"BEFORE (is_blocking): TP={b['tp']} FP={b['fp']} TN={b['tn']} FN={b['fn']} | Prec={b['prec']:.4f} Rec={b['rec']:.4f} F1={b['f1']:.4f} FPR={b['fpr']:.4f} | Avg={b['avg_ms']:.3f}ms P95={b['p95_ms']:.3f}ms")
        print(f"AFTER  (is_blocking): TP={res['tp']} FP={res['fp']} TN={res['tn']} FN={res['fn']} | Prec={res['precision']:.4f} Rec={res['recall']:.4f} F1={res['f1']:.4f} FPR={res['fpr']:.4f} | Avg={res['avg_ms']:.3f}ms P95={res['p95_ms']:.3f}ms")
        print(f"REVIEW SIGNALS ONLY : att={res['review_signals_att']} ben={res['review_signals_ben']}")
        br = res["block_plus_review"]
        print(f"AFTER (blk+review)  : TP={br['tp']} FP={br['fp']} TN={br['tn']} FN={br['fn']} | Prec={br['precision']:.4f} Rec={br['recall']:.4f} F1={br['f1']:.4f} FPR={br['fpr']:.4f}\n")

        print(f"{'RuleID':<21} {'Mode':<8} {'Blk':>4} {'Att':>5} {'Ben':>5} {'RawPrec':>8} {'CalPrec':>8}")
        print("-" * 68)
        for r in res["per_rule"]:
            rp = f"{r['raw_prec']:.4f}" if r["raw_prec"] is not None else "N/A"
            cp = f"{r['cal_prec']:.4f}" if r["cal_prec"] is not None else "N/A"
            print(f"{r['rule_id']:<21} {r['mode']:<8} {str(r['can_block']):>4} {r['att']:>5} {r['ben']:>5} {rp:>8} {cp:>8}")
        print()


if __name__ == "__main__":
    main()
