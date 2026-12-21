"""Benchmark CPU inference latency (batch=1, max_len=256) and peak RAM for a downloaded transformer candidate.

Does NOT install torch or transformers into the project venv.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark CPU latency for a transformer candidate folder.")
    parser.add_argument("--model-dir", type=Path, required=True, help="Candidate folder (e.g. backend/app/ml/artifacts_candidates/roberta_real)")
    parser.add_argument("--test-csv", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "splits_v3" / "test.csv")
    parser.add_argument("--n-prompts", type=int, default=200)
    parser.add_argument("--max-len", type=int, default=256)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        print(f"Optional dependency missing ({exc}). torch/transformers are not installed in this environment.")
        print("How to run this benchmark (in a separate venv or Colab CPU runtime):")
        print("  1. python -m venv .venv-bench && .venv-bench\\Scripts\\activate")
        print("  2. pip install -r backend/ml_colab/requirements-colab.txt")
        print(f"  3. python backend/scripts/bench_transformer_cpu.py --model-dir \"{args.model_dir}\" --test-csv \"{args.test_csv}\"")
        return 0

    if not args.model_dir.exists():
        print(f"Model directory not found: {args.model_dir}", file=sys.stderr)
        return 1

    # Import minimal normalizer helper from ml_colab without pulling app code.
    colab_dir = Path(__file__).resolve().parents[1] / "ml_colab"
    sys.path.insert(0, str(colab_dir))
    from train_transformer import encode_head_tail, normalize_preserve_case

    df = pd.read_csv(args.test_csv)
    rng = np.random.default_rng(args.seed)
    n = min(args.n_prompts, len(df))
    idx = rng.choice(len(df), size=n, replace=False)
    texts: List[str] = [normalize_preserve_case(str(df.iloc[i]["text"])) for i in idx]

    tracemalloc.start()
    tokenizer = AutoTokenizer.from_pretrained(str(args.model_dir))
    model = AutoModelForSequenceClassification.from_pretrained(str(args.model_dir))
    model.to("cpu")
    model.eval()

    with torch.no_grad():
        for t in texts[: args.warmup]:
            enc = encode_head_tail(tokenizer, t, max_len=args.max_len)
            model(
                input_ids=torch.tensor([enc["input_ids"]], dtype=torch.long),
                attention_mask=torch.tensor([enc["attention_mask"]], dtype=torch.long),
            )

        latencies_ms: List[float] = []
        for t in texts:
            t0 = time.perf_counter()
            enc = encode_head_tail(tokenizer, t, max_len=args.max_len)
            model(
                input_ids=torch.tensor([enc["input_ids"]], dtype=torch.long),
                attention_mask=torch.tensor([enc["attention_mask"]], dtype=torch.long),
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    _, peak_traced_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rss_mb = None
    try:
        import psutil  # type: ignore

        rss_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 2)
    except Exception:
        pass

    result = {
        "model_dir": str(args.model_dir),
        "n_prompts": n,
        "batch_size": 1,
        "max_len": args.max_len,
        "median_ms": round(float(np.median(latencies_ms)), 2),
        "p95_ms": round(float(np.percentile(latencies_ms, 95)), 2),
        "mean_ms": round(float(np.mean(latencies_ms)), 2),
        "peak_python_traced_mb": round(peak_traced_bytes / (1024 * 1024), 2),
        "process_rss_mb": rss_mb,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
