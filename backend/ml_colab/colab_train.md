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
