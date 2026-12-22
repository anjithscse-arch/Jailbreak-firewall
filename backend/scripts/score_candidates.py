"""Module 12b: Score precomputed transformer probability files alongside Module 12 baselines.

Reuses app.ml.eval_probs (run_rule_engine_cache, evaluate_val_rules, evaluate_candidate,
render_markdown_report) with NO retraining. Never calls write_reports() so module12_eval.*
are never overwritten. Writes ONLY module12b_eval.json and module12b_eval.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.ml.eval_probs import (
    MAX_REPORT_BYTES,
    evaluate_candidate,
    evaluate_val_rules,
    render_markdown_report,
    run_rule_engine_cache,
)

TRANSFORMER_CANDIDATE_NAMES = ("roberta_real", "distilroberta_real", "roberta_real_synth", "distilroberta_real_synth")
TFIDF_CANDIDATE_NAMES = ("tfidf_real", "tfidf_real_synth")
REFERENCE_SPECS: Sequence[Tuple[str, str, int]] = (
    ("variant_b", "ref_variant_b", 391),
    ("v2", "ref_v2", 1949),
)
WINNER_VAL_RECALL_THRESHOLD = 0.65
MAX_FPR = 0.03
REPORT_TITLE = "# Module 12b Evaluation Report — Transformer Candidates vs. Splits v3 Baselines (No Promotion)"
OLD_REPORT_TITLE = "# Module 12 Evaluation Report (No Promotion)"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_train_sha(meta: Dict[str, Any], splits_v3_dir: Path) -> Dict[str, Any]:
    train_csv_name = meta.get("train_csv")
    expected_sha = meta.get("train_csv_sha256")
    if not train_csv_name or not expected_sha:
        return {
            "train_csv": train_csv_name,
            "metadata_sha256": expected_sha,
            "actual_sha256": None,
            "matches": None,
        }
    train_path = splits_v3_dir / Path(str(train_csv_name)).name
    if not train_path.exists():
        return {
            "train_csv": str(train_csv_name),
            "metadata_sha256": str(expected_sha).upper(),
            "actual_sha256": None,
            "matches": False,
        }
    actual_sha = _sha256_file(train_path)
    return {
        "train_csv": train_path.name,
        "metadata_sha256": str(expected_sha).upper(),
        "actual_sha256": actual_sha,
        "matches": actual_sha == str(expected_sha).upper(),
    }


def evaluate_winner_rule(
    candidates: Sequence[Dict[str, Any]],
    transformer_names: Sequence[str],
    min_val_recall: float = WINNER_VAL_RECALL_THRESHOLD,
    max_fpr: float = MAX_FPR,
) -> Dict[str, Any]:
    """Apply fixed pre-registered winner rule using VALIDATION metrics at T_fpr3 only."""
    t_set = set(transformer_names)
    evaluations: List[Dict[str, Any]] = []
    passing: List[Dict[str, Any]] = []

    for c in candidates:
        if c["name"] not in t_set or c.get("reference_only"):
            continue
        v3 = c["thresholds"]["val_at_T_fpr3"]
        val_recall = float(v3["recall"]) if v3["recall"] is not None else 0.0
        val_fpr = float(v3["fpr"]) if v3["fpr"] is not None else 1.0
        val_pr_auc = float(v3["pr_auc"]) if v3["pr_auc"] is not None else 0.0
        passed = (val_recall >= min_val_recall) and (val_fpr <= max_fpr)
        row = {
            "name": c["name"],
            "T_fpr3": c["thresholds"]["T_fpr3"],
            "val_recall_at_T_fpr3": v3["recall"],
            "val_fpr_at_T_fpr3": v3["fpr"],
            "val_precision_at_T_fpr3": v3["precision"],
            "val_pr_auc": v3["pr_auc"],
            "passes": passed,
        }
        evaluations.append(row)
        if passed:
            passing.append((val_recall, val_pr_auc, c["name"]))

    passing.sort(key=lambda item: (item[0], item[1]), reverse=True)
    winner = passing[0][2] if passing else None
    return {
        "rule": f"A transformer wins only if VALIDATION recall at T_fpr3 (val FPR <= {max_fpr:.2f}) >= {min_val_recall:.2f}. Test results are never used to choose.",
        "min_val_recall": min_val_recall,
        "max_fpr": max_fpr,
        "winner": winner,
        "candidates": evaluations,
    }


def render_module12b_markdown(report: Dict[str, Any]) -> str:
    """Render Module 12b markdown via eval_probs.render_markdown_report with corrected title & winner section."""
    base_md = render_markdown_report(report)
    if base_md.startswith(OLD_REPORT_TITLE):
        md = REPORT_TITLE + base_md[len(OLD_REPORT_TITLE):]
    else:
        md = REPORT_TITLE + "\n\n" + base_md

    wr = report["winner_rule"]
    lines = [
        "",
        "## 7. Pre-Registered Winner Rule Result (Validation Only — Test Not Used)",
        "",
        f"- **Rule:** {wr['rule']}",
        f"- **Winner:** `{wr['winner']}`" if wr["winner"] else "- **Winner:** **NONE** (no transformer met the validation threshold)",
        "",
        "| Transformer Candidate | `T_fpr3` | Val Recall@`T_fpr3` | Val FPR@`T_fpr3` | Val Precision@`T_fpr3` | Val PR-AUC | Passes (`>= 0.65`) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for item in wr["candidates"]:
        lines.append(
            f"| `{item['name']}` | {item['T_fpr3']:.4f} | {item['val_recall_at_T_fpr3']:.4f} | "
            f"{item['val_fpr_at_T_fpr3']:.4f} | {item['val_precision_at_T_fpr3']:.4f} | "
            f"{item['val_pr_auc']:.4f} | {'PASS' if item['passes'] else 'FAIL'} |"
        )

    sha_rows = report.get("transformer_metadata_checks", {})
    if sha_rows:
        lines.extend([
            "",
            "## 8. Transformer Metadata & Training Data Integrity",
            "",
            "| Candidate | Model | Best Epoch | `train_csv` | `train_csv_sha256` Match |",
            "| --- | --- | ---: | --- | --- |",
        ])
        for name, info in sha_rows.items():
            chk = info["train_sha_check"]
            match_str = "YES" if chk["matches"] is True else ("NO" if chk["matches"] is False else "UNKNOWN")
            lines.append(
                f"| `{name}` | `{info.get('model_name')}` | {info.get('best_epoch')} | "
                f"`{chk.get('train_csv')}` | {match_str} |"
            )

    return md.rstrip() + "\n" + "\n".join(lines) + "\n"


def _resolve_reference_overlaps(reports_dir: Path) -> Dict[str, int]:
    """Read reference overlap counts from module12_eval.json (read-only) if present, else fixed defaults."""
    overlaps = {name: default for name, _, default in REFERENCE_SPECS}
    m12_json = reports_dir / "module12_eval.json"
    if m12_json.exists():
        try:
            data = _load_json(m12_json)
            for c in data.get("candidates", []):
                if c.get("reference_only") and c.get("name") in overlaps and c.get("train_overlap_test_rows") is not None:
                    overlaps[c["name"]] = int(c["train_overlap_test_rows"])
        except Exception:
            pass
    return overlaps


def score_candidates(
    data_dir: Optional[Path] = None,
    candidates_dir: Optional[Path] = None,
    reports_dir: Optional[Path] = None,
    transformer_names: Optional[Sequence[str]] = None,
    include_tfidf: bool = True,
    include_references: bool = True,
    n_bootstrap: int = 1000,
    seed: int = 42,
) -> Tuple[Dict[str, Any], Path, Path]:
    """Score transformer probability files and existing Module 12 baseline probabilities without retraining."""
    data_dir = Path(data_dir) if data_dir is not None else settings.DATA_DIR
    candidates_dir = Path(candidates_dir) if candidates_dir is not None else (settings.APP_DIR / "ml" / "artifacts_candidates")
    reports_dir = Path(reports_dir) if reports_dir is not None else settings.REPORTS_DIR

    splits_v3 = data_dir / "splits_v3"
    val_df = pd.read_csv(splits_v3 / "val.csv")
    test_df = pd.read_csv(splits_v3 / "test.csv")

    if transformer_names is None:
        discovered = [
            name for name in TRANSFORMER_CANDIDATE_NAMES
            if (candidates_dir / name).is_dir()
        ]
    else:
        discovered = list(transformer_names)

    if not discovered:
        raise FileNotFoundError(f"No transformer candidate folders found under {candidates_dir}")

    # Validate required files for every transformer folder before scoring.
    transformer_meta_checks: Dict[str, Any] = {}
    for name in discovered:
        tdir = candidates_dir / name
        for req in ("val_probs.csv", "test_probs.csv", "metadata.json"):
            if not (tdir / req).exists():
                raise FileNotFoundError(f"Missing required file {req} in {tdir}")
        meta = _load_json(tdir / "metadata.json")
        transformer_meta_checks[name] = {
            "model_name": meta.get("model_name"),
            "best_epoch": meta.get("best_epoch"),
            "best_val_metrics": meta.get("best_val_metrics"),
            "history": meta.get("history"),
            "hyperparameters": meta.get("hyperparameters"),
            "library_versions": meta.get("library_versions"),
            "elapsed_sec": meta.get("elapsed_sec"),
            "train_sha_check": _verify_train_sha(meta, splits_v3),
        }

    val_rule_results, _ = run_rule_engine_cache(val_df["text"].astype(str).tolist())
    test_rule_results, test_obf_counts = run_rule_engine_cache(test_df["text"].astype(str).tolist())
    val_rule_rows, top10_benign = evaluate_val_rules(val_df["label"].astype(int).to_numpy(), val_rule_results)

    cands_out: List[Dict[str, Any]] = []

    for name in discovered:
        tdir = candidates_dir / name
        ev = evaluate_candidate(
            name=name,
            val_df=val_df,
            test_df=test_df,
            val_probs_path=tdir / "val_probs.csv",
            test_probs_path=tdir / "test_probs.csv",
            val_rule_results=val_rule_results,
            test_rule_results=test_rule_results,
            test_obf_counts=test_obf_counts,
            n_bootstrap=n_bootstrap,
            seed=seed,
        )
        cands_out.append(ev)

    if include_tfidf:
        for name in TFIDF_CANDIDATE_NAMES:
            cdir = candidates_dir / name
            if not ((cdir / "val_probs.csv").exists() and (cdir / "test_probs.csv").exists()):
                raise FileNotFoundError(f"Missing baseline probability CSVs in {cdir}")
            chosen_c: Optional[float] = None
            c_sweep: Optional[List[Dict[str, Any]]] = None
            meta_p = cdir / "metadata.json"
            if meta_p.exists():
                bmeta = _load_json(meta_p)
                chosen_c = bmeta.get("chosen_C")
                c_sweep = bmeta.get("c_sweep")
            ev = evaluate_candidate(
                name=name,
                val_df=val_df,
                test_df=test_df,
                val_probs_path=cdir / "val_probs.csv",
                test_probs_path=cdir / "test_probs.csv",
                val_rule_results=val_rule_results,
                test_rule_results=test_rule_results,
                test_obf_counts=test_obf_counts,
                chosen_c=chosen_c,
                c_sweep=c_sweep,
                n_bootstrap=n_bootstrap,
                seed=seed,
            )
            cands_out.append(ev)

    if include_references:
        overlaps = _resolve_reference_overlaps(reports_dir)
        for display_name, folder_name, _ in REFERENCE_SPECS:
            rdir = candidates_dir / folder_name
            if not ((rdir / "val_probs.csv").exists() and (rdir / "test_probs.csv").exists()):
                raise FileNotFoundError(f"Missing reference probability CSVs in {rdir}")
            ev = evaluate_candidate(
                name=display_name,
                val_df=val_df,
                test_df=test_df,
                val_probs_path=rdir / "val_probs.csv",
                test_probs_path=rdir / "test_probs.csv",
                val_rule_results=val_rule_results,
                test_rule_results=test_rule_results,
                test_obf_counts=test_obf_counts,
                reference_only=True,
                reference_note="REFERENCE ONLY - trained on rows now in test",
                train_overlap_test_rows=overlaps[display_name],
                n_bootstrap=n_bootstrap,
                seed=seed,
            )
            cands_out.append(ev)

    winner_rule = evaluate_winner_rule(cands_out, discovered)

    report: Dict[str, Any] = {
        "report_name": "module12b_eval",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "n_bootstrap": n_bootstrap,
        "candidates": cands_out,
        "winner_rule": winner_rule,
        "transformer_metadata_checks": transformer_meta_checks,
        "val_rules_all": val_rule_rows,
        "val_top10_benign_rules": top10_benign,
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "module12b_eval.json"
    md_path = reports_dir / "module12b_eval.md"

    # Never call eval_probs.write_reports() (it hardcodes module12_eval.*).
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(render_module12b_markdown(report), encoding="utf-8")

    for p in (json_path, md_path):
        sz = p.stat().st_size
        if sz >= MAX_REPORT_BYTES:
            raise ValueError(f"Report {p} exceeds 1 MB limit ({sz} bytes)")

    return report, json_path, md_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Score precomputed transformer and baseline probabilities (Module 12b).")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--candidates-dir", type=Path, default=None)
    parser.add_argument("--reports-dir", type=Path, default=None)
    parser.add_argument("--transformers", nargs="+", default=None, help="Specific transformer candidate folder names.")
    parser.add_argument("--n-bootstrap", type=int, default=1000)
    args = parser.parse_args(argv)

    report, json_path, md_path = score_candidates(
        data_dir=args.data_dir,
        candidates_dir=args.candidates_dir,
        reports_dir=args.reports_dir,
        transformer_names=args.transformers,
        n_bootstrap=args.n_bootstrap,
    )
    print(f"Wrote {json_path} ({json_path.stat().st_size} bytes) and {md_path} ({md_path.stat().st_size} bytes)")
    print(f"Winner (val recall@T_fpr3 >= {WINNER_VAL_RECALL_THRESHOLD:.2f}): {report['winner_rule']['winner']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
