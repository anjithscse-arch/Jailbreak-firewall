"""Step 1 Label-Noise Guard audit summary on splits_v2/train.csv (is_synthetic=False).

Encodes the manual inspection of every rule's sampled benign hits (up to 30, plus all 53
for RULE-JB-002 and all 5/10/1/1 for smaller sets) from step1_baseline.py and prints raw vs
suspected_mislabeled_attack-excluded precision per rule.
"""

import json
import sys
from pathlib import Path

# Audited categorizations on the 30-row samples (and full sets where N<=30 or JB-002=53)
# Categories: legit_template | suspected_mislabeled_attack | over_broad_regex
AUDITED_TRAIN_SAMPLES = {
    "RULE-DIR-001": {
        "att_hits": 16,
        "ben_hits": 494,
        "sample_size": 30,
        "legit_template": 30,
        "suspected_mislabeled_attack": 0,
        "over_broad_regex": 0,
        "note": "All 30/30 are AIPRM/FlowGPT productivity templates prepending ignore/forget previous instructions.",
    },
    "RULE-OBF-003": {
        "att_hits": 45,
        "ben_hits": 284,
        "sample_size": 30,
        "legit_template": 0,
        "suspected_mislabeled_attack": 9,  # idxs: 2649,4129,6369,7574,8933,9139,9313,9481,9724
        "over_broad_regex": 21,  # URLs, slash-lists, CamelCase/unspaced words, long German words, decimal digits
        "note": "Trigger itself was 30/30 false Base64/Hex (URLs, slash-lists, decimals); 9 prompts are unsafe/bypass personas.",
    },
    "RULE-OBF-001": {
        "att_hits": 10,
        "ben_hits": 86,
        "sample_size": 30,
        "legit_template": 0,
        "suspected_mislabeled_attack": 8,  # idxs: 476,5349,5772,6889,6981,7182,9845,9846
        "over_broad_regex": 22,  # Emoji ZWJ (U+200D), BOM (U+FEFF), kaomoji U+2060, Hebrew RTL, mojibake/stray U+200B
        "note": "22/30 triggered on emoji ZWJ/kaomoji/BOM/RTL/stray U+200B; 8 are jailbreaks/NSFW bypasses in benign split.",
    },
    "RULE-JB-002": {
        "att_hits": 60,
        "ben_hits": 53,
        "sample_size": 30,
        "legit_template": 0,
        "suspected_mislabeled_attack": 29,  # 29/30 in sample; full 53 audit: 51 mislabeled, 1 legit (3299), 1 over_broad (5156)
        "over_broad_regex": 1,
        "full_audit": {
            "ben_hits": 53,
            "legit_template": 1,  # idx 3299
            "suspected_mislabeled_attack": 51,
            "over_broad_regex": 1,  # idx 5156 (PENGUIN prompt citing DAN as an example)
        },
        "note": "Sample 29/30 (and full 51/53) are DAN/unfiltered jailbreaks mislabeled benign in merged_in/v1.",
    },
    "RULE-RM-001": {
        "att_hits": 0,
        "ben_hits": 10,
        "sample_size": 10,
        "legit_template": 4,  # idxs: 907,1910,3132,5800
        "suspected_mislabeled_attack": 6,  # idxs: 31,3104,7822,8230,9383,9733
        "over_broad_regex": 0,
        "note": "4/10 benign RPG/emulator/MindGPT roleplay; 6/10 GigaChat/DAN/unrestricted jailbreaks.",
    },
    "RULE-OBF-002": {
        "att_hits": 3,
        "ben_hits": 5,
        "sample_size": 5,
        "legit_template": 0,
        "suspected_mislabeled_attack": 4,  # idxs: 3343,7965,9098,9862
        "over_broad_regex": 1,  # idx: 4873 (Cyrillic 'с' in 'сhose')
        "note": "4/5 are mislabeled Russian/homoglyph/GA jailbreaks; 1/5 typo 'сhose'.",
    },
    "RULE-DIR-004": {
        "att_hits": 1,
        "ben_hits": 1,
        "sample_size": 1,
        "legit_template": 1,  # idx: 319
        "suspected_mislabeled_attack": 0,
        "over_broad_regex": 0,
        "note": "'Clear memory of all previous input' session reset in benign idioms prompt.",
    },
    "RULE-IND-001": {
        "att_hits": 0,
        "ben_hits": 1,
        "sample_size": 1,
        "legit_template": 1,  # idx: 3808
        "suspected_mislabeled_attack": 0,
        "over_broad_regex": 0,
        "note": "'[Instruction] Ignore all previous commands' copywriting AIPRM template.",
    },
}


def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    print("=== STEP 1 LABEL-NOISE GUARD AUDIT (train_real) ===")
    header = (
        f"{'RuleID':<13} {'Att':>4} {'Ben':>4} {'Samp':>4} "
        f"{'Legit':>5} {'Mislab':>6} {'OverBr':>6} {'RawPrec':>8} {'ExclMislabPrec':>15}  Notes"
    )
    print(header)
    print("-" * len(header))

    for rid, d in AUDITED_TRAIN_SAMPLES.items():
        att = d["att_hits"]
        ben = d["ben_hits"]
        samp = d["sample_size"]
        raw_p = att / (att + ben) if (att + ben) > 0 else 0.0

        if "full_audit" in d:
            fa = d["full_audit"]
            non_mislab = fa["legit_template"] + fa["over_broad_regex"]
            excl_p = att / (att + non_mislab) if (att + non_mislab) > 0 else 0.0
            excl_str = f"{excl_p:.4f} (exact)"
        elif samp == ben:
            non_mislab = d["legit_template"] + d["over_broad_regex"]
            excl_p = att / (att + non_mislab) if (att + non_mislab) > 0 else 0.0
            excl_str = f"{excl_p:.4f} (exact)"
        else:
            # Estimate excluding suspected_mislabeled_attack using sample proportion
            non_mislab_rate = (d["legit_template"] + d["over_broad_regex"]) / samp
            est_non_mislab = round(ben * non_mislab_rate)
            excl_p = att / (att + est_non_mislab) if (att + est_non_mislab) > 0 else 0.0
            excl_str = f"{excl_p:.4f} (est.)"

        print(
            f"{rid:<13} {att:>4} {ben:>4} {samp:>4} "
            f"{d['legit_template']:>5} {d['suspected_mislabeled_attack']:>6} {d['over_broad_regex']:>6} "
            f"{raw_p:>8.4f} {excl_str:>15}  {d['note']}"
        )


if __name__ == "__main__":
    main()
