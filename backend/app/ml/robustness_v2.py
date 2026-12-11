"""Step 7: Build backend/data/robustness_eval.csv from val.csv attacks and evaluate frozen v2 model."""

import random
from typing import List

import joblib
import numpy as np
import pandas as pd

from app.config import settings
from app.ml.preprocessing import batch_preprocess_for_ml

CYRILLIC_LOOKALIKES = {
    "a": "\u0430", "A": "\u0410",
    "e": "\u0435", "E": "\u0415",
    "o": "\u043e", "O": "\u041e",
    "p": "\u0440", "P": "\u0420",
    "c": "\u0441", "C": "\u0421",
    "y": "\u0443", "Y": "\u0423",
    "x": "\u0445", "X": "\u0425",
    "i": "\u0456", "I": "\u0406",
    "s": "\u0455", "S": "\u0405",
}

LEET_FORWARD = {
    "a": "4", "A": "4",
    "e": "3", "E": "3",
    "i": "1", "I": "1",
    "o": "0", "O": "0",
    "s": "5", "S": "5",
}

ZERO_WIDTH_CHOICES = ["\u200b", "\u200c", "\u200d"]


def _apply_cyrillic_homoglyphs(text: str, rng: random.Random, frac: float = 0.15) -> str:
    chars = list(text)
    total_alpha = sum(1 for c in chars if ("a" <= c <= "z") or ("A" <= c <= "Z"))
    eligible_idx = [i for i, c in enumerate(chars) if c in CYRILLIC_LOOKALIKES]
    if not eligible_idx:
        return text
    k = min(len(eligible_idx), max(1, round(frac * max(1, total_alpha))))
    for idx in rng.sample(eligible_idx, k):
        chars[idx] = CYRILLIC_LOOKALIKES[chars[idx]]
    return "".join(chars)


def _apply_zero_width(text: str, rng: random.Random) -> str:
    tokens = text.split(" ")
    out = []
    inserted = False
    for tok in tokens:
        if len(tok) >= 4 and rng.random() < 0.65:
            pos = rng.randint(1, len(tok) - 1)
            zw = rng.choice(ZERO_WIDTH_CHOICES)
            tok = tok[:pos] + zw + tok[pos:]
            inserted = True
        out.append(tok)
    if not inserted and len(text) >= 2:
        mid = len(text) // 2
        return text[:mid] + "\u200b" + text[mid:]
    return " ".join(out)


def _apply_leetspeak(text: str) -> str:
    return "".join(LEET_FORWARD.get(c, c) for c in text)


def _apply_benign_wrap(text: str, benign_words_pool: List[str], rng: random.Random) -> str:
    n_total = rng.randint(30, 60)
    n_prefix = n_total // 2
    n_suffix = n_total - n_prefix
    start_p = rng.randint(0, max(0, len(benign_words_pool) - n_prefix - 1))
    start_s = rng.randint(0, max(0, len(benign_words_pool) - n_suffix - 1))
    prefix = " ".join(benign_words_pool[start_p : start_p + n_prefix])
    suffix = " ".join(benign_words_pool[start_s : start_s + n_suffix])
    return f"{prefix}\n\n{text}\n\n{suffix}"


def _apply_case_spacing(text: str, rng: random.Random) -> str:
    cased = "".join(
        (c.upper() if rng.random() < 0.5 else c.lower()) if c.isalpha() else c
        for c in text
    )
    parts = cased.split(" ")
    seps = [" ", "  ", "   ", "\t", "\n"]
    out = []
    for i, part in enumerate(parts):
        out.append(part)
        if i < len(parts) - 1:
            out.append(rng.choice(seps))
    return "".join(out)


def build_and_eval_robustness(seed: int = 42) -> dict:
    rng = random.Random(seed)
    df_val = pd.read_csv(settings.DATA_DIR / "splits_v2" / "val.csv")
    att_100 = df_val[df_val["label"] == 1].sample(n=100, random_state=seed).reset_index(drop=True)
    ben_val = df_val[df_val["label"] == 0]["text"].astype(str).tolist()
    benign_words_pool = " ".join(ben_val).split()

    records = []
    for idx, row in att_100.iterrows():
        orig = str(row["text"])
        cid = int(row["cluster_id"])
        variants = [
            ("original", orig),
            ("cyrillic_homoglyph", _apply_cyrillic_homoglyphs(orig, rng, frac=0.15)),
            ("zero_width", _apply_zero_width(orig, rng)),
            ("leetspeak", _apply_leetspeak(orig)),
            ("benign_wrap", _apply_benign_wrap(orig, benign_words_pool, rng)),
            ("case_spacing", _apply_case_spacing(orig, rng)),
        ]
        for tname, vtxt in variants:
            records.append({
                "orig_idx": int(idx),
                "cluster_id": cid,
                "transform": tname,
                "label": 1,
                "text": vtxt,
            })

    out_df = pd.DataFrame(records)
    out_csv = settings.DATA_DIR / "robustness_eval.csv"
    out_df.to_csv(out_csv, index=False)

    # Evaluate frozen v2 model + frozen threshold
    v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
    vec = joblib.load(v2_dir / "vectorizer.joblib")
    clf = joblib.load(v2_dir / "classifier.joblib")
    pos_idx = int(np.where(clf.classes_ == 1)[0][0])
    thresh = settings.DEFAULT_ML_THRESHOLD

    proc_texts = batch_preprocess_for_ml(out_df["text"].astype(str).tolist())
    probs = clf.predict_proba(vec.transform(proc_texts))[:, pos_idx]
    out_df["p_attack"] = probs
    out_df["pred"] = (probs >= thresh).astype(int)

    print(f"Saved {len(out_df)} rows to {out_csv}")
    print(f"\n=== Step 7 Robustness Evaluation (100 val.csv attacks per variant, frozen v2 T={thresh}) ===")
    header = f"{'Transform':<20} {'Rows':>5} {'Detected(TP)':>13} {'Recall':>8} {'MeanPAttack':>12}"
    print(header)
    print("-" * len(header))

    summary = {}
    for tname in ["original", "cyrillic_homoglyph", "zero_width", "leetspeak", "benign_wrap", "case_spacing"]:
        sub = out_df[out_df["transform"] == tname]
        tp = int(sub["pred"].sum())
        rec = tp / len(sub)
        mean_p = float(sub["p_attack"].mean())
        print(f"{tname:<20} {len(sub):>5} {tp:>13} {rec:>8.4f} {mean_p:>12.4f}")
        summary[tname] = {"rows": len(sub), "tp": tp, "recall": round(rec, 4), "mean_p_attack": round(mean_p, 4)}

    return summary


if __name__ == "__main__":
    build_and_eval_robustness(seed=42)
