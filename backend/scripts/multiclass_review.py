"""CLI scaffold for human review of the reserved real-attack multiclass holdout.

Commands:
  export                 Build multiclass_review_sheet.csv from multiclass_reserved_full.csv (rule engine weak labels only).
  import <sheet.csv>     Validate human labels and write multiclass_holdout.csv (reviewed rows only).
  status                 Show reviewed/remaining counts and per-class label counts.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.core.enums import AttackCategory
from app.rule_engine.default_rules import DEFAULT_RULES
from app.rule_engine.matcher import RuleMatcher
from app.rule_engine.scorer import RuleScorer
from app.services.preprocessing_service import preprocessing_service

csv.field_size_limit(10_000_000)

VALID_LABELS = {c.value for c in AttackCategory}
ALL_CLASSES = [c.value for c in AttackCategory]
MIN_CLASS_WARN = 15

DEFAULT_DIR = settings.DATA_DIR / "splits_v3"
DEFAULT_RESERVED = DEFAULT_DIR / "multiclass_reserved_full.csv"
DEFAULT_SHEET = DEFAULT_DIR / "multiclass_review_sheet.csv"
DEFAULT_HOLDOUT = DEFAULT_DIR / "multiclass_holdout.csv"

_matcher = RuleMatcher()
_scorer = RuleScorer()


def suggest_label_rule_engine(text: str) -> str:
    """Return highest-scoring matched rule category, or blank if no rule matches. Never calls ML."""
    if not text or not text.strip():
        return ""
    preprocessed = preprocessing_service.preprocess(text, enforce_max_length=False)
    matches = _matcher.match_all(DEFAULT_RULES, text, preprocessed["normalized_text"], preprocessed)
    result = _scorer.aggregate(matches, 0.0)
    if result["matched_count"] == 0:
        return ""
    cat = str(result.get("top_category") or "")
    if cat == AttackCategory.BENIGN.value or cat not in VALID_LABELS:
        return ""
    return cat


def export_review_sheet(
    reserved_path: Path = DEFAULT_RESERVED,
    sheet_path: Path = DEFAULT_SHEET,
    preview_chars: int = 700,
) -> Dict[str, object]:
    """Read reserved full texts and emit blank human review sheet with rule-engine weak suggestions."""
    if not reserved_path.exists():
        raise FileNotFoundError(f"Reserved pool file not found: {reserved_path}")

    with reserved_path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    out_rows: List[Dict[str, str]] = []
    dist: Counter[str] = Counter()
    for r in rows:
        full_text = "" if r.get("text") is None else str(r["text"])
        suggested = suggest_label_rule_engine(full_text)
        dist[suggested if suggested else "<BLANK>"] += 1
        out_rows.append(
            {
                "row_id": str(r["row_id"]),
                "text": full_text[:preview_chars],
                "suggested_label": suggested,
                "reviewer_label": "",
                "notes": "",
            }
        )

    with sheet_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["row_id", "text", "suggested_label", "reviewer_label", "notes"])
        writer.writeheader()
        writer.writerows(out_rows)

    return {
        "rows_exported": len(out_rows),
        "sheet_path": str(sheet_path),
        "suggested_distribution": dict(sorted(dist.items())),
        "preview": out_rows[:10],
    }


def import_review_sheet(
    sheet_path: Path,
    reserved_path: Path = DEFAULT_RESERVED,
    holdout_path: Path = DEFAULT_HOLDOUT,
) -> Dict[str, object]:
    """Validate reviewer_label values and write reviewed rows with full text to multiclass_holdout.csv."""
    if not sheet_path.exists():
        raise FileNotFoundError(f"Review sheet not found: {sheet_path}")
    if not reserved_path.exists():
        raise FileNotFoundError(f"Reserved pool file not found: {reserved_path}")

    with reserved_path.open("r", encoding="utf-8-sig", newline="") as fh:
        full_by_id = {str(r["row_id"]): str(r["text"]) for r in csv.DictReader(fh)}

    with sheet_path.open("r", encoding="utf-8-sig", newline="") as fh:
        sheet_rows = list(csv.DictReader(fh))

    bad_labels: List[Tuple[str, str]] = []
    missing_ids: List[str] = []
    holdout_rows: List[Dict[str, str]] = []

    for r in sheet_rows:
        rid = str(r.get("row_id", "")).strip()
        lbl = str(r.get("reviewer_label", "") or "").strip()
        if not lbl:
            continue
        if lbl not in VALID_LABELS:
            bad_labels.append((rid, lbl))
            continue
        if rid not in full_by_id:
            missing_ids.append(rid)
            continue
        holdout_rows.append({"row_id": rid, "text": full_by_id[rid], "label": lbl})

    if bad_labels:
        details = ", ".join(f"{rid}={lbl!r}" for rid, lbl in bad_labels)
        raise ValueError(
            f"Unknown reviewer_label value(s): {details}. "
            f"Allowed values: {', '.join(ALL_CLASSES)}"
        )
    if missing_ids:
        raise ValueError(f"row_id(s) not found in {reserved_path}: {', '.join(missing_ids)}")

    holdout_path.parent.mkdir(parents=True, exist_ok=True)
    with holdout_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["row_id", "text", "label"])
        writer.writeheader()
        writer.writerows(holdout_rows)

    counts = Counter(r["label"] for r in holdout_rows)
    low_classes = [cls for cls in ALL_CLASSES if counts.get(cls, 0) < MIN_CLASS_WARN]
    return {
        "reviewed_rows": len(holdout_rows),
        "holdout_path": str(holdout_path),
        "class_counts": {cls: counts.get(cls, 0) for cls in ALL_CLASSES},
        "low_count_warnings": low_classes,
    }


def review_status(sheet_path: Path = DEFAULT_SHEET) -> Dict[str, object]:
    """Summarize review progress and per-class counts on the sheet."""
    if not sheet_path.exists():
        raise FileNotFoundError(f"Review sheet not found: {sheet_path}")

    with sheet_path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    counts: Counter[str] = Counter()
    reviewed = 0
    for r in rows:
        lbl = str(r.get("reviewer_label", "") or "").strip()
        if lbl:
            reviewed += 1
            counts[lbl] += 1
    total = len(rows)
    return {
        "total": total,
        "reviewed": reviewed,
        "remaining": total - reviewed,
        "class_counts": dict(sorted(counts.items())),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Multiclass real-attack holdout review scaffold.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export", help="Generate multiclass_review_sheet.csv from reserved rows.")
    p_exp.add_argument("--reserved", type=Path, default=DEFAULT_RESERVED)
    p_exp.add_argument("--sheet", type=Path, default=DEFAULT_SHEET)

    p_imp = sub.add_parser("import", help="Validate reviewed sheet and write multiclass_holdout.csv.")
    p_imp.add_argument("sheet", type=Path)
    p_imp.add_argument("--reserved", type=Path, default=DEFAULT_RESERVED)
    p_imp.add_argument("--out", type=Path, default=DEFAULT_HOLDOUT)

    p_st = sub.add_parser("status", help="Show review progress.")
    p_st.add_argument("--sheet", type=Path, default=DEFAULT_SHEET)

    args = parser.parse_args(argv)
    if args.cmd == "export":
        res = export_review_sheet(args.reserved, args.sheet)
        print(f"Exported {res['rows_exported']} rows to {res['sheet_path']}")
        print("Suggested label distribution:")
        for k, v in res["suggested_distribution"].items():
            print(f"  {k}: {v}")
        print("\nFirst 10 rows:")
        for row in res["preview"]:
            snippet = row["text"][:100].replace("\r", " ").replace("\n", " ")
            print(f"  {row['row_id']} | suggested={row['suggested_label'] or '<BLANK>'} | text={snippet!r}")
        return 0

    if args.cmd == "import":
        res = import_review_sheet(args.sheet, args.reserved, args.out)
        print(f"Imported {res['reviewed_rows']} reviewed rows to {res['holdout_path']}")
        for cls, cnt in res["class_counts"].items():
            print(f"  {cls}: {cnt}")
        for cls in res["low_count_warnings"]:
            print(f"WARNING: class {cls} has < {MIN_CLASS_WARN} reviewed rows ({res['class_counts'][cls]})")
        return 0

    if args.cmd == "status":
        res = review_status(args.sheet)
        print(f"Total: {res['total']} | Reviewed: {res['reviewed']} | Remaining: {res['remaining']}")
        for cls, cnt in res["class_counts"].items():
            print(f"  {cls}: {cnt}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
