# PART 3a — Colab Training Docs, Dependencies & `train_transformer.py`

## `backend/ml_colab/colab_train.md` (129 lines, 4902 bytes)

````markdown
# Training Transformer Candidates on Google Colab (Free T4 GPU)

This guide runs `train_transformer.py` on a free Google Colab T4 GPU to produce `roberta-base` (the reference paper's model) and `distilroberta-base` candidates evaluated by the exact same `splits_v3` harness used for the TF-IDF baselines.

Nothing is installed into your local `backend/.venv`, and nothing is auto-promoted into the firewall.

---

## 1. Upload Inputs to Google Drive

The four `splits_v3` CSVs are **gitignored** and derived strictly from public prompt-injection benchmark datasets (no private user logs). Create a folder in Google Drive called `PI_fireWall_colab/` and upload:

- From `backend/data/splits_v3/`:
  - `train_real.csv`
  - `train_real_plus_synth.csv`
  - `val.csv`
  - `test.csv`
- From `backend/ml_colab/`:
  - `train_transformer.py`
  - `requirements-colab.txt`

---

## 2. Create a Colab Notebook (T4 GPU)

1. Open [Google Colab](https://colab.research.google.com/) and create a new notebook.
2. Go to **Runtime → Change runtime type → T4 GPU**.
3. Mount Drive and copy files to local Colab disk for fast I/O:

```python
from google.colab import drive
drive.mount("/content/drive")

!mkdir -p /content/work/outputs
!cp /content/drive/MyDrive/PI_fireWall_colab/* /content/work/
%cd /content/work
```

4. Install Colab dependencies (only in Colab, never in your local app venv):

```bash
!pip install -q -r requirements-colab.txt
```

---

## 3. Train Candidates

Run **`roberta-base`** (paper baseline model) on `train_real.csv` (and optionally `train_real_plus_synth.csv`):

```bash
!python train_transformer.py \
  --model roberta-base \
  --train train_real.csv \
  --val val.csv \
  --test test.csv \
  --max_len 256 --epochs 3 --batch 16 --lr 2e-5 --seed 42 \
  --out /content/drive/MyDrive/PI_fireWall_colab/outputs/roberta_real
```

Run **`distilroberta-base`** (smaller/faster candidate for CPU serving):

```bash
!python train_transformer.py \
  --model distilroberta-base \
  --train train_real.csv \
  --val val.csv \
  --test test.csv \
  --max_len 256 --epochs 3 --batch 16 --lr 2e-5 --seed 42 \
  --out /content/drive/MyDrive/PI_fireWall_colab/outputs/distilroberta_real
```

*(Optionally repeat with `--train train_real_plus_synth.csv` and `--out .../roberta_real_synth` or `distilroberta_real_synth`.)*

### Expected Runtime (Free Colab T4, `max_len=256`, `epochs=3`, `batch=16`, `fp16`)

| Model | Dataset | Approx. Runtime |
| --- | --- | --- |
| `roberta-base` | `train_real.csv` (10,108 rows) | ~8–12 min |
| `roberta-base` | `train_real_plus_synth.csv` (10,849 rows) | ~9–13 min |
| `distilroberta-base` | `train_real.csv` (10,108 rows) | ~4–7 min |
| `distilroberta-base` | `train_real_plus_synth.csv` (10,849 rows) | ~5–8 min |

---

## 4. Resuming After a Colab Disconnect

Writing `--out` directly to Google Drive persists a full checkpoint (`checkpoints/checkpoint_epoch_<e>.pt` with model, optimizer, scheduler, scaler, best epoch, and history) after every epoch. If Colab disconnects:

1. Reconnect runtime (T4 GPU), mount Drive, reinstall `requirements-colab.txt`, and copy `train_transformer.py` + CSVs back to `/content/work`.
2. Re-run the exact same command with **`--resume`** added:

```bash
!python train_transformer.py \
  --model roberta-base \
  --train train_real.csv \
  --val val.csv \
  --test test.csv \
  --max_len 256 --epochs 3 --batch 16 --lr 2e-5 --seed 42 \
  --out /content/drive/MyDrive/PI_fireWall_colab/outputs/roberta_real \
  --resume
```

*(Note: `test.csv` is read ONLY once after training finishes and the best epoch by val PR-AUC is restored.)*

---

## 5. Package, Download, and Place Locally

Zip each completed candidate folder (you can omit `checkpoints/` and `best_state/` to keep the download small):

```bash
%cd /content/drive/MyDrive/PI_fireWall_colab/outputs
!zip -r roberta_real.zip roberta_real -x "roberta_real/checkpoints/*" "roberta_real/best_state/*"
!zip -r distilroberta_real.zip distilroberta_real -x "distilroberta_real/checkpoints/*" "distilroberta_real/best_state/*"
```

Download the zips to your machine and unzip them into:

- `backend/app/ml/artifacts_candidates/roberta_real/`
- `backend/app/ml/artifacts_candidates/distilroberta_real/`

Each folder will contain `config.json`, model weights (`model.safetensors` or `pytorch_model.bin`), tokenizer files, `val_probs.csv`, `test_probs.csv`, and `metadata.json` (`backend/app/ml/artifacts_candidates/` is gitignored).

---

## 6. Evaluate Locally (Without `torch`)

Pass `val_probs.csv` and `test_probs.csv` directly into `app.ml.eval_probs` (which requires only numpy/pandas/scikit-learn). To benchmark CPU inference latency afterwards, run `backend/scripts/bench_transformer_cpu.py` in a separate venv or Colab CPU runtime.

````

## `backend/ml_colab/requirements-colab.txt` (6 lines, 107 bytes)

```text
torch>=2.1.0
transformers>=4.40.0
accelerate>=0.30.0
scikit-learn>=1.4.0
pandas>=2.0.0
numpy>=1.26.0

```

## `backend/ml_colab/train_transformer.py` (387 lines, 16888 bytes)

```python
"""Self-contained Transformer binary classifier trainer for Google Colab (no PI_fireWall app imports).

Usage example:
  python train_transformer.py --model roberta-base \
      --train train_real.csv --val val.csv --test test.csv \
      --max_len 256 --epochs 3 --batch 16 --lr 2e-5 --seed 42 \
      --out outputs/roberta_real
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score

# Copied verbatim from app.core.constants.ZERO_WIDTH_CHARS and app.ml.preprocessing.ML_HOMOGLYPH_MAP.
ZERO_WIDTH_CHARS = {
    "\u200B", "\u200C", "\u200D", "\uFEFF", "\u2060", "\u180E",
    "\u200E", "\u200F", "\u202A", "\u202B", "\u202C", "\u202D",
    "\u202E", "\u00AD",
}
ML_HOMOGLYPH_MAP = {
    "\u0430": "a", "\u0410": "A", "\u0435": "e", "\u0415": "E",
    "\u043e": "o", "\u041e": "O", "\u0440": "p", "\u0420": "P",
    "\u0441": "c", "\u0421": "C", "\u0443": "y", "\u0423": "Y",
    "\u0445": "x", "\u0425": "X", "\u0456": "i", "\u0406": "I",
    "\u0458": "j", "\u0408": "J", "\u0455": "s", "\u0405": "S",
    "\u03b1": "a", "\u0391": "A", "\u03bf": "o", "\u039f": "O",
    "\u03c1": "p", "\u03a1": "P",
}
_HOMOGLYPH_TRANS = str.maketrans(ML_HOMOGLYPH_MAP)
_WHITESPACE_RE = re.compile(r"\s+")

ALLOWED_MODELS = ("roberta-base", "distilroberta-base", "bert-base-uncased")


def normalize_preserve_case(text: str) -> str:
    """Minimal normalization mirroring preprocess_for_ml WITHOUT lowercasing."""
    if not text or not isinstance(text, str):
        return ""
    nfkc = unicodedata.normalize("NFKC", text)
    cleaned = [
        ch
        for ch in nfkc
        if not (ch in ZERO_WIDTH_CHARS or (unicodedata.category(ch) in ("Cf", "Cc") and ch not in ("\n", "\r", "\t")))
    ]
    de_homoglyph = "".join(cleaned).translate(_HOMOGLYPH_TRANS)
    return _WHITESPACE_RE.sub(" ", de_homoglyph).strip()


def encode_head_tail(
    tokenizer: Any,
    text: str,
    max_len: int = 256,
    head_budget: int = 192,
    tail_budget: int = 64,
) -> Dict[str, List[int]]:
    """Tokenize text keeping head (~192) and tail (~64) tokens when exceeding max_len."""
    raw_ids = tokenizer.encode(text, add_special_tokens=False)
    special = tokenizer.num_special_tokens_to_add(pair=False)
    content_max = max(2, int(max_len) - int(special))

    if len(raw_ids) > content_max:
        if head_budget + tail_budget == content_max:
            h_len, t_len = head_budget, tail_budget
        else:
            # Preserve exact 192:64 ratio within available content slots (e.g. 190 + 64 when 2 special tokens used).
            t_len = min(tail_budget, max(1, content_max - 1))
            h_len = content_max - t_len
            if h_len > head_budget:
                h_len = head_budget
                t_len = content_max - h_len
        raw_ids = raw_ids[:h_len] + raw_ids[-t_len:]

    input_ids = tokenizer.build_inputs_with_special_tokens(raw_ids)
    attention_mask = [1] * len(input_ids)
    return {"input_ids": input_ids, "attention_mask": attention_mask}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _seed_everything(seed: int, torch_mod: Any) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch_mod.manual_seed(seed)
    if torch_mod.cuda.is_available():
        torch_mod.cuda.manual_seed_all(seed)


def _write_probs_csv(path: Path, labels: Sequence[int], probs: Sequence[float]) -> None:
    pd.DataFrame(
        {
            "row_id": list(range(len(labels))),
            "label": [int(x) for x in labels],
            "p_attack": [round(float(p), 8) for p in probs],
        }
    ).to_csv(path, index=False)


def _val_metrics(y_true: np.ndarray, p_attack: np.ndarray) -> Dict[str, Any]:
    preds = (p_attack >= 0.5).astype(int)
    pr_auc = float(average_precision_score(y_true, p_attack)) if len(np.unique(y_true)) == 2 else 0.0
    roc_auc = float(roc_auc_score(y_true, p_attack)) if len(np.unique(y_true)) == 2 else 0.0
    return {
        "pr_auc": round(pr_auc, 6),
        "roc_auc": round(roc_auc, 6),
        "f1_at_0_5": round(float(f1_score(y_true, preds, zero_division=0)), 6),
        "precision_at_0_5": round(float(precision_score(y_true, preds, zero_division=0)), 6),
        "recall_at_0_5": round(float(recall_score(y_true, preds, zero_division=0)), 6),
    }


def _find_latest_checkpoint(ckpt_dir: Path) -> Optional[Path]:
    if not ckpt_dir.exists():
        return None
    ckpts = sorted(ckpt_dir.glob("checkpoint_epoch_*.pt"), key=lambda p: int(p.stem.split("_")[-1]))
    return ckpts[-1] if ckpts else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Train a binary transformer prompt-injection detector.")
    parser.add_argument("--model", required=True, choices=ALLOWED_MODELS)
    parser.add_argument("--train", required=True, type=Path)
    parser.add_argument("--val", required=True, type=Path)
    parser.add_argument("--test", required=True, type=Path)
    parser.add_argument("--max_len", type=int, default=256)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--resume", action="store_true", help="Resume from latest epoch checkpoint in --out/checkpoints/.")
    args = parser.parse_args()

    import sklearn
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset
    import transformers
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    t_start = time.perf_counter()
    _seed_everything(args.seed, torch)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_fp16 = device.type == "cuda"
    print(f"Device: {device} | fp16: {use_fp16} | model: {args.model}")

    out_dir: Path = args.out
    ckpt_dir = out_dir / "checkpoints"
    best_dir = out_dir / "best_state"
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    best_dir.mkdir(parents=True, exist_ok=True)

    train_sha = _sha256_file(args.train)
    train_df = pd.read_csv(args.train)
    val_df = pd.read_csv(args.val)

    tokenizer = AutoTokenizer.from_pretrained(args.model)

    class HeadTailDataset(Dataset):
        def __init__(self, texts: Sequence[str], labels: Optional[Sequence[int]] = None):
            self.encodings = [encode_head_tail(tokenizer, normalize_preserve_case(t), args.max_len) for t in texts]
            self.labels = [int(x) for x in labels] if labels is not None else None

        def __len__(self) -> int:
            return len(self.encodings)

        def __getitem__(self, idx: int) -> Dict[str, Any]:
            item = dict(self.encodings[idx])
            if self.labels is not None:
                item["label"] = self.labels[idx]
            return item

    def collate_fn(batch: List[Dict[str, Any]]) -> Dict[str, Any]:
        pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else 0
        max_b = max(len(x["input_ids"]) for x in batch)
        input_ids = []
        attention_mask = []
        for x in batch:
            pad_len = max_b - len(x["input_ids"])
            input_ids.append(x["input_ids"] + [pad_id] * pad_len)
            attention_mask.append(x["attention_mask"] + [0] * pad_len)
        out = {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
        }
        if "label" in batch[0]:
            out["labels"] = torch.tensor([x["label"] for x in batch], dtype=torch.long)
        return out

    train_labels = train_df["label"].astype(int).to_numpy()
    val_labels = val_df["label"].astype(int).to_numpy()

    print("Tokenizing train and val splits (head 192 / tail 64, case preserved)...")
    train_ds = HeadTailDataset(train_df["text"].astype(str).tolist(), train_labels)
    val_ds = HeadTailDataset(val_df["text"].astype(str).tolist(), val_labels)

    train_loader = DataLoader(train_ds, batch_size=args.batch, shuffle=True, collate_fn=collate_fn)
    val_loader = DataLoader(val_ds, batch_size=max(32, args.batch * 2), shuffle=False, collate_fn=collate_fn)

    # Inverse-frequency class weights for imbalanced binary classification (~7% attacks).
    n_total = len(train_labels)
    c0 = int(np.sum(train_labels == 0))
    c1 = int(np.sum(train_labels == 1))
    w0 = n_total / (2.0 * max(1, c0))
    w1 = n_total / (2.0 * max(1, c1))
    class_weights = torch.tensor([w0, w1], dtype=torch.float32, device=device)
    print(f"Class counts: 0={c0}, 1={c1} | CE weights: [{w0:.4f}, {w1:.4f}]")

    criterion = nn.CrossEntropyLoss(weight=class_weights)
    model = AutoModelForSequenceClassification.from_pretrained(args.model, num_labels=2).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    total_steps = math.ceil(len(train_loader) * args.epochs)
    warmup_steps = int(0.06 * total_steps)
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=warmup_steps, num_training_steps=total_steps)
    scaler = torch.cuda.amp.GradScaler(enabled=use_fp16)

    start_epoch = 1
    best_pr_auc = -1.0
    best_epoch = 0
    best_val_metrics: Dict[str, Any] = {}
    history: List[Dict[str, Any]] = []

    if args.resume:
        latest = _find_latest_checkpoint(ckpt_dir)
        if latest is not None:
            print(f"Resuming from checkpoint: {latest}")
            state = torch.load(latest, map_location=device)
            model.load_state_dict(state["model_state_dict"])
            optimizer.load_state_dict(state["optimizer_state_dict"])
            scheduler.load_state_dict(state["scheduler_state_dict"])
            if use_fp16 and state.get("scaler_state_dict") is not None:
                scaler.load_state_dict(state["scaler_state_dict"])
            start_epoch = int(state["epoch"]) + 1
            best_pr_auc = float(state["best_pr_auc"])
            best_epoch = int(state["best_epoch"])
            best_val_metrics = dict(state["best_val_metrics"])
            history = list(state["history"])
            print(f"Resumed at epoch {start_epoch} (best_epoch={best_epoch}, best_pr_auc={best_pr_auc:.6f})")
        else:
            print("No checkpoint found; starting from epoch 1.")

    def predict_probs(loader: DataLoader) -> np.ndarray:
        model.eval()
        probs_all: List[float] = []
        with torch.no_grad():
            for batch in loader:
                input_ids = batch["input_ids"].to(device)
                attention_mask = batch["attention_mask"].to(device)
                with torch.cuda.amp.autocast(enabled=use_fp16):
                    logits = model(input_ids=input_ids, attention_mask=attention_mask).logits
                probs = torch.softmax(logits.float(), dim=-1)[:, 1].cpu().numpy()
                probs_all.extend(probs.tolist())
        return np.asarray(probs_all, dtype=np.float64)

    for epoch in range(start_epoch, args.epochs + 1):
        t_ep = time.perf_counter()
        model.train()
        running_loss = 0.0
        for step, batch in enumerate(train_loader, start=1):
            optimizer.zero_grad(set_to_none=True)
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"].to(device)
            with torch.cuda.amp.autocast(enabled=use_fp16):
                logits = model(input_ids=input_ids, attention_mask=attention_mask).logits
                loss = criterion(logits, labels)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            running_loss += float(loss.item())

        avg_loss = running_loss / max(1, len(train_loader))
        val_probs = predict_probs(val_loader)
        vm = _val_metrics(val_labels, val_probs)
        ep_sec = time.perf_counter() - t_ep
        row_hist = {"epoch": epoch, "train_loss": round(avg_loss, 6), "elapsed_sec": round(ep_sec, 1), **vm}
        history.append(row_hist)
        print(f"Epoch {epoch}/{args.epochs} | loss={avg_loss:.4f} | val_pr_auc={vm['pr_auc']:.4f} | val_roc_auc={vm['roc_auc']:.4f} | val_f1@0.5={vm['f1_at_0_5']:.4f} ({ep_sec:.1f}s)")

        if vm["pr_auc"] > best_pr_auc:
            best_pr_auc = vm["pr_auc"]
            best_epoch = epoch
            best_val_metrics = vm
            torch.save(model.state_dict(), best_dir / "best_model.pt")
            print(f"  -> New best epoch {best_epoch} (val PR-AUC={best_pr_auc:.6f})")

        # Save per-epoch resumable checkpoint.
        ckpt_path = ckpt_dir / f"checkpoint_epoch_{epoch}.pt"
        torch.save(
            {
                "epoch": epoch,
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "scheduler_state_dict": scheduler.state_dict(),
                "scaler_state_dict": scaler.state_dict() if use_fp16 else None,
                "best_pr_auc": best_pr_auc,
                "best_epoch": best_epoch,
                "best_val_metrics": best_val_metrics,
                "history": history,
            },
            ckpt_path,
        )

    # Restore best epoch weights strictly chosen by val PR-AUC.
    best_model_file = best_dir / "best_model.pt"
    if best_model_file.exists():
        model.load_state_dict(torch.load(best_model_file, map_location=device))

    # Emit val_probs.csv from best model.
    best_val_probs = predict_probs(val_loader)
    _write_probs_csv(out_dir / "val_probs.csv", val_labels, best_val_probs)

    # Save HuggingFace model + tokenizer cleanly.
    model.save_pretrained(str(out_dir))
    tokenizer.save_pretrained(str(out_dir))

    # Read --test ONLY NOW, strictly after model selection is complete, solely to write probabilities.
    test_df = pd.read_csv(args.test)
    test_labels = test_df["label"].astype(int).to_numpy()
    test_ds = HeadTailDataset(test_df["text"].astype(str).tolist(), test_labels)
    test_loader = DataLoader(test_ds, batch_size=max(32, args.batch * 2), shuffle=False, collate_fn=collate_fn)
    test_probs = predict_probs(test_loader)
    _write_probs_csv(out_dir / "test_probs.csv", test_labels, test_probs)

    metadata = {
        "model_name": args.model,
        "hyperparameters": {
            "max_len": args.max_len,
            "head_budget": 192,
            "tail_budget": 64,
            "epochs": args.epochs,
            "batch": args.batch,
            "lr": args.lr,
            "warmup_ratio": 0.06,
            "fp16": use_fp16,
            "class_weights": [round(w0, 6), round(w1, 6)],
        },
        "preprocessing": "normalize_preserve_case (NFKC, zero-width/control strip, Cyrillic/Greek homoglyph map, whitespace collapse; NO lowercasing)",
        "seed": args.seed,
        "train_csv": str(args.train),
        "train_csv_sha256": train_sha,
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "best_epoch": best_epoch,
        "best_val_metrics": best_val_metrics,
        "history": history,
        "library_versions": {
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "sklearn": sklearn.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
        "elapsed_sec": round(time.perf_counter() - t_start, 2),
        "timestamp": pd.Timestamp.now(tz="UTC").isoformat(),
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Done. Saved model, tokenizer, val_probs.csv, test_probs.csv, metadata.json to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

```

