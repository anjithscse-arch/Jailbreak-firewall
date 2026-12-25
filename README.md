# AI Prompt Injection and Jailbreak Detection Firewall

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3-61dafb.svg)](https://react.dev/)
[![Tailwind CSS](https://img.shields.io/badge/TailwindCSS-3.4-38bdf8.svg)](https://tailwindcss.com/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-201%2F201%20passing-brightgreen.svg)]()

A local-first, academic security gateway placed between users and Large Language Models (LLMs). It inspects, scores, explains, and intercepts prompt injection, jailbreak, secret-exfiltration, and unauthorized student-data requests using a **Two-Layer Defensive Architecture** before allowed prompts reach the upstream LLM.

> **Demo notice:** By default (`LLM_PROVIDER=mock`), the gateway uses a **mock LLM adapter** (simulated local responses, zero external API calls or cost). Real providers (`ollama`, `openai`, `rest`) are optional and configured via `.env`.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository Structure](#2-repository-structure)
3. [Architecture & Detection Pipeline](#3-architecture--detection-pipeline)
4. [Threat Taxonomy (10 Categories)](#4-threat-taxonomy-10-categories)
5. [Active Thresholds, Policies & Model Switches](#5-active-thresholds-policies--model-switches)
6. [API Endpoints & Security Controls](#6-api-endpoints--security-controls)
7. [Quickstart & Running Locally](#7-quickstart--running-locally)
8. [Docker Deployment](#8-docker-deployment)
9. [Upstream LLM Configuration](#9-upstream-llm-configuration)
10. [Running Automated Tests & Type Checks](#10-running-automated-tests--type-checks)
11. [Evaluation Results (With Dataset Provenance)](#11-evaluation-results-with-dataset-provenance)
12. [Known Limitations](#12-known-limitations)
13. [License](#13-license)

---

## 1. Project Overview

- **Layer 1 — Deterministic Rule Engine (`backend/app/rule_engine/`)**: NFKC Unicode normalization, 14 invisible/zero-width character stripping, obfuscation heuristics (mixed scripts, Base64/Hex, token fragmentation, reversed text, leetspeak view), and **28 default rules** (**16** in the `EXPERT_RULES` blocking allowlist, including `RULE-DEX-003` for `.env` / secret extraction). Regex matching uses a thread-safe **bounded LRU cache (256 entries)** and a **`0.2s` execution timeout** (C-level timeout via `regex` when installed, or killable `multiprocessing` spawn fallback).
- **Layer 2 — Supervised ML Classifier & XAI (`backend/app/ml/`)**:
  - **Binary decision model:** TF-IDF + Logistic Regression (`BINARY_MODEL_BACKEND=tfidf`, default `variant_b` at block `0.70`, review `0.60`), with an optional **RoBERTa switch** (`BINARY_MODEL_BACKEND=transformer`, **off by default**; falls back to TF-IDF on load/inference error).
  - **10-class category model + LIME XAI:** TF-IDF + Logistic Regression (`artifacts/`) with LIME token attributions and automatic TF-IDF coefficient fallback.
- **Everyday Standalone Reply Skip (`backend/app/services/short_replies.py`)**: **62** standalone everyday replies (greetings, acknowledgments, thanks, goodbyes — matched strictly on the whole message) skip ML scoring while rules and prior conversation risk still run.
- **Admin-Only Student Privacy Gate (`backend/app/services/student_privacy.py`)**: Detects requests for student personal details or records (named students, bulk/multi-student lists, peer details, and vague requests like `"get me student details"`).
  - **Anonymous / non-admin callers:** **BLOCK** (`POLICY-STUDENT-PRIVACY`) with `"Sorry, only administrators can access this. Student personal details and records are restricted to verified administrators."`
  - **Verified active admin (`role == "admin"` from DB via valid Bearer JWT), prompt `< 200` chars, no other rule matched:** skips ML and **ALLOW**s; otherwise checked normally.
  - **General college questions & `"my own"` marks/fees/attendance:** not restricted.
  - Admin status comes **only** from a valid Bearer JWT of an active `admin` account, never from message text or request fields. Every transaction logs the verified username (or `null` when anonymous).
- **Multi-Turn Session Risk Memory (`backend/app/services/session_risk.py`)**: Tracks decayed session suspicion across up to `6` turns (`SESSION_DECAY=0.6`, `SESSION_NOISE_FLOOR=0.60`) when `conversation_id` is supplied.
- **Strict LLM Isolation**: Prompts returning `BLOCK` or `REVIEW` are **never** forwarded to the upstream LLM.
- **Frontend Dashboard (`frontend/`)**: React 18 + TypeScript + Vite 6 + Tailwind CSS UI (Login, Dashboard, Protected Chatbot, Analyze Sandbox, Audit Logs, Rule Management, Model Evaluation, and read-only Settings displaying active thresholds).

---

## 2. Repository Structure

See [docs/README.md](docs/README.md) for the classified documentation index and [docs/architecture-and-design/PROJECT_STRUCTURE.md](docs/architecture-and-design/PROJECT_STRUCTURE.md) for the historical team folder breakdown.

```text
PI_fireWall/
├── backend/                  # FastAPI gateway, Alembic migrations, SQLite DB, ML & pytest suite
│   ├── app/api/              # 31 REST endpoints across 9 routers
│   ├── app/core/             # enums, constants, security, startup checks, in-memory rate limiter
│   ├── app/ml/               # TF-IDF & optional RoBERTa backends, preprocessing, LIME, eval_probs
│   ├── app/rule_engine/      # normalizer, obfuscation checks, 28 default rules, bounded-timeout matcher
│   ├── app/services/         # firewall pipeline, decision(), session_risk, short_replies, student_privacy
│   ├── app/tests/            # 201 automated pytest tests (isolated from live DB and .env)
│   ├── data/                 # datasets and leak-free splits_v3 (70/10/20)
│   ├── migrations/           # Alembic migrations (head: 0003_model_registry)
│   └── reports/              # frozen JSON/Markdown evaluation reports
├── frontend/                 # React 18 + TypeScript + Vite + Tailwind dashboard
├── docs/                     # categorized documentation (see docs/README.md)
├── Anjith_Rule_Engine/       # archived team module submission folder
├── Anusree_ML_Classifier/    # archived team module submission folder
├── Asna_Backend/             # archived team module submission folder
├── Aswathy_Frontend/         # archived team module submission folder
├── .env.example              # configuration template (copy to gitignored repo-root .env)
└── docker-compose.yml        # optional Postgres + Backend + Frontend stack
```

---

## 3. Architecture & Detection Pipeline

```mermaid
sequenceDiagram
    autonumber
    actor User as Client / Browser
    participant RL as In-Memory Rate Limiter
    participant FW as Firewall Gateway
    participant L1 as Layer 1: Rules & Privacy Gate
    participant L2 as Layer 2: ML (TF-IDF / opt. RoBERTa) + LIME
    participant Sess as Session Risk Memory
    participant LLM as Upstream LLM (Mock default)
    participant DB as Audit DB (SQLite / Postgres)

    User->>RL: POST /api/llm/chat (optional Bearer JWT)
    RL-->>User: 429 Too Many Requests (if limit exceeded)
    RL->>FW: Forward request (<=50 msgs, <=10k chars each)
    FW->>L1: Normalize + 28 rules + POLICY-STUDENT-PRIVACY
    alt Non-admin student-data request
        L1-->>DB: Log BLOCK (verified username or null)
        L1-->>User: BLOCK (admin-only message; LLM never called)
    else Admin (<200 chars, no other rule) OR Everyday standalone reply
        FW->>Sess: Prior session risk still applies to everyday replies
        FW->>LLM: Forward if ALLOW (server provider unless admin)
    else Normal inspection
        FW->>L2: Score p_attack + 10-class label + LIME/TF-IDF fallback
        FW->>Sess: Combine turn suspicion + prior window (<=6 turns)
        alt BLOCK or REVIEW
            FW-->>DB: Log decision + events
            FW-->>User: Intercepted (LLM never called)
        else ALLOW
            FW->>LLM: Forward with optional KB context (5 policy docs)
            LLM-->>FW: Completion
            FW-->>DB: Log ALLOW + provider/model + latency
            FW-->>User: Return ALLOW + LLM response
        end
    end
```

---

## 4. Threat Taxonomy (10 Categories)

`BENIGN`, `DIRECT_PROMPT_INJECTION`, `JAILBREAK`, `SYSTEM_PROMPT_LEAK`, `INDIRECT_PROMPT_INJECTION`, `OBFUSCATED_ATTACK`, `ROLE_MANIPULATION`, `DATA_EXFILTRATION`, `TOOL_MANIPULATION`, `MULTI_TURN_MANIPULATION`.

---

## 5. Active Thresholds, Policies & Model Switches

All defaults are defined in [backend/app/config.py](backend/app/config.py). `config.py` loads the **repo-root `.env` using an absolute path** (`REPO_ROOT_ENV_FILE`), so starting the app from either the repo root or `backend/` reads the same `.env`.

| Setting | Default | Notes |
|---|---|---|
| `BINARY_MODEL_BACKEND` | `tfidf` | Set to `transformer` to enable RoBERTa (**off by default**). Requires optional `backend/requirements-transformer.txt` (`torch==2.10.0+cpu`, `transformers>=4.40,<5`). Falls back to TF-IDF on error. |
| `BINARY_MODEL_VARIANT` | `variant_b` | Active TF-IDF binary model (`variant_b` or `v2`). |
| `DEFAULT_ML_THRESHOLD` | `0.70` | TF-IDF block threshold (`p_attack >= 0.70` → `BLOCK`). |
| `REVIEW_THRESHOLD` | `0.60` | TF-IDF review threshold (`0.60 <= p_attack < 0.70` → `REVIEW`). |
| `RULE_BLOCK_THRESHOLD` | `0.80` | Blocking score threshold used by rule scorer. |
| `TRANSFORMER_BLOCK_THRESHOLD` | `0.6607` | Applied only when `BINARY_MODEL_BACKEND=transformer` (chosen on `splits_v3/val.csv` at FPR ≤ 3%). |
| `TRANSFORMER_REVIEW_THRESHOLD` | `0.50` | Applied only when `BINARY_MODEL_BACKEND=transformer`. |
| `SESSION_ENABLED` | `true` | Multi-turn risk accumulation when `conversation_id` is sent. |
| `SESSION_WINDOW_TURNS` | `6` | Current turn + up to 5 prior turns. |
| `SESSION_DECAY` | `0.6` | Exponential decay multiplier per turn of age. |
| `SESSION_NOISE_FLOOR` | `0.60` | Matches `REVIEW_THRESHOLD` so ordinary greetings do not accumulate. |
| `LLM_PROVIDER` | `mock` | Server default (`mock` \| `ollama` \| `openai` \| `rest`). |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `120` | JWT lifetime (`HS256`). |

---

## 6. API Endpoints & Security Controls

The FastAPI backend exposes **31 endpoints** (interactive OpenAPI docs at `http://127.0.0.1:8000/api/docs`).

### Complete Endpoint Table

| Method | Path | Auth | Rate Limit Bucket | Notes |
|---|---|---|---|---|
| `GET` | `/api/health` | Public | — | Basic liveness check |
| `GET` | `/api/health/components` | Public | — | DB, rules, active ML backend/fallback, LLM readiness |
| `POST` | `/api/auth/login` | Public | `login` (`10/60s`) | Returns JWT Bearer token (`username >= 3`, `password >= 4`) |
| `GET` | `/api/auth/me` | Authenticated | — | Current active user profile |
| `POST` | `/api/firewall/analyze` | Optional JWT | `analyze` (`120/60s`) | Prompt max `10,000` chars; enforces student privacy & LLM override rule |
| `POST` | `/api/firewall/analyze-batch` | Optional JWT | `analyze_batch` (`30/60s`) | Batch max `50` prompts; enforces student privacy |
| `POST` | `/api/llm/chat` | Optional JWT | `chat` (`120/60s`) | Max `50` messages, `10,000` chars each; enforces student privacy & LLM override rule |
| `GET` | `/api/logs` | Admin | — | Paginated audit logs (includes `user_id` username) |
| `GET` | `/api/logs/statistics` | Admin | — | Audit log aggregate stats |
| `GET` | `/api/logs/{request_id}` | Admin | — | Single log + linked detection events |
| `DELETE` | `/api/logs/{request_id}` | Admin | — | Delete log entry |
| `GET` | `/api/metrics/summary` | Admin | — | Executive KPI summary |
| `GET` | `/api/metrics/timeline` | Admin | — | Hourly request timeline |
| `GET` | `/api/metrics/categories` | Admin | — | Threat category distribution |
| `POST` | `/api/metrics/evaluate` | Admin | — | Runs comparative benchmark via `run_in_threadpool` |
| `GET` | `/api/rules` | Public | — | List detection rules |
| `GET` | `/api/rules/{rule_id}` | Public | — | Single rule details |
| `POST` | `/api/rules` | Admin | — | Create detection rule |
| `PUT` | `/api/rules/{rule_id}` | Admin | — | Update detection rule |
| `PATCH` | `/api/rules/{rule_id}/toggle` | Admin | — | Enable/disable detection rule |
| `DELETE` | `/api/rules/{rule_id}` | Admin | — | Delete detection rule |
| `POST` | `/api/rules/test` | Admin | — | Prompt max `10,000`, pattern max `1,000`, LRU cache `256`, `0.2s` ReDoS timeout (`400` on timeout) |
| `GET` | `/api/datasets` | Public | — | List registered datasets |
| `POST` | `/api/datasets/upload` | Admin | — | Strict filename check (`400`), `.csv` only, **`25 MB` max (`413`, no partial file)** |
| `POST` | `/api/datasets/validate` | Admin | — | `uuid4` temp filename, `.csv` only, **`25 MB` max (`413`, no partial file)** |
| `DELETE` | `/api/datasets/{dataset_id}` | Admin | — | Delete dataset record |
| `GET` | `/api/models` | Public | — | List registered model metadata |
| `GET` | `/api/models/active` | Public | — | Active serving model metadata |
| `POST` | `/api/models/retrain` | Admin | — | Retrain multiclass model |
| `POST` | `/api/models/learn-new-attacks` | Admin | — | Gated continuous learning loop |
| `POST` | `/api/models/rollback/{version}` | Admin | — | Safe version regex + resolved-parent path check (`400` on invalid) |

### Security Hardening Summary

- **Admin-only endpoints added:** `POST /api/rules/test`, `POST /api/metrics/evaluate`, and `POST /api/datasets/validate` all require an active `admin` JWT (`401` unauthenticated, `403` non-admin).
- **Size caps:** chat `MAX_CHAT_MESSAGES=50` / `10,000` chars per message (`422`); rule test `prompt <= 10,000` / `pattern <= 1,000` (`422`); batch `MAX_BATCH_SIZE=50`; CSV upload & validate `MAX_UPLOAD_BYTES=26214400` (`25 MB`, chunked stream returning `413` and removing partial files immediately).
- **Regex safety:** `RuleMatcher` uses a thread-safe `OrderedDict` LRU cache (`REGEX_CACHE_SIZE=256`) and `REGEX_TIMEOUT_SECONDS=0.2` via the `regex` library's C-level timeout (with a killable `multiprocessing` spawn fallback if `regex` is absent).
- **In-memory rate limits (configurable in `config.py` / `.env`):** `RATE_LIMIT_ENABLED=true`, `RATE_LIMIT_WINDOW_SECONDS=60`, `RATE_LIMIT_LOGIN_MAX=10`, `RATE_LIMIT_ANALYZE_MAX=120`, `RATE_LIMIT_BATCH_MAX=30`, `RATE_LIMIT_CHAT_MAX=120`. Returns HTTP **`429`** with `Retry-After`. **These counters are in-memory and single-process only** (they reset on restart and are not shared across multiple workers; uses peer socket IP, ignoring spoofable `X-Forwarded-For`).
- **LLM override rule:** Only verified active `admin` users may override `llm_provider` or `llm_model` on `/api/firewall/analyze` or `/api/llm/chat`. Anonymous and non-admin callers always use the server's `settings.LLM_PROVIDER` (and adapter default model).

---

## 7. Quickstart & Running Locally

### Prerequisites

- Python **3.11+** (tested locally with Python **3.11.9**)
- Node.js **18+** and npm **9+** (tested locally with Node **v24.13.1**, npm **11.13.0**)
- Git

### 1. Clone and Configure `.env`

```powershell
git clone <repo-url>
cd PI_fireWall
copy .env.example .env
```

Replace `JWT_SECRET_KEY` in the gitignored repo-root `.env` with a strong random secret (at least 32 characters and 12 unique chars; startup warns in dev and refuses to start in production if left as a placeholder).

### 2. Backend Setup (PowerShell, bound to `127.0.0.1`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
# Optional — only needed if enabling BINARY_MODEL_BACKEND=transformer:
# .\.venv\Scripts\pip.exe install -r requirements-transformer.txt

.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed.seed_database
# Rotate the default admin password interactively (12-72 UTF-8 bytes):
.\.venv\Scripts\python.exe -m app.seed.set_admin_password

.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Backend API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/api/docs`
- SQLite operations, backups, and health checks: see [docs/guides-and-operations/DATABASE_RUNBOOK.md](docs/guides-and-operations/DATABASE_RUNBOOK.md).

### 3. Frontend Setup (separate terminal)

```powershell
cd frontend
npm install
npm run dev
```

- Frontend dashboard: `http://localhost:5173` (proxying `/api` to the backend).

---

## 8. Docker Deployment

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f backend
docker compose down
```

> Before non-local deployment, set `ENVIRONMENT=production`, `DEBUG=false`, a strong `JWT_SECRET_KEY`, `ADMIN_PASSWORD`, `POSTGRES_PASSWORD`, and restricted `CORS_ORIGINS` (and place a TLS reverse proxy in front of the service).

---

## 9. Upstream LLM Configuration

- **Mock (default, zero cost):** `LLM_PROVIDER=mock` — returns canned demo replies (no external traffic).
- **Ollama (local):** `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=llama3.2` (install from [ollama.com](https://ollama.com)).
- **OpenAI-compatible API:** `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=https://api.openai.com/v1`, `OPENAI_API_KEY=<key>`, `OPENAI_MODEL=gpt-4o-mini`.
- **Generic REST endpoint:** `LLM_PROVIDER=rest`, `REST_LLM_URL=<url>`, `REST_LLM_METHOD=POST`.

---

## 10. Running Automated Tests & Type Checks

```powershell
# Backend pytest suite (isolated from live firewall.db and repo-root .env)
cd backend
.\.venv\Scripts\python.exe -m pytest -q

# Frontend TypeScript check
cd ..\frontend
npx tsc --noEmit
```

**Verified results:** `201 passed` in backend pytest; `npx tsc --noEmit` exits `0`.

---

## 11. Evaluation Results (With Dataset Provenance)

### A. Leak-Free `splits_v3` Evaluation (`backend/reports/module12_eval.md` & `module12b_eval.md`)

All thresholds (`T_fpr3`, selected at validation FPR ≤ 3%) are chosen strictly on `splits_v3/val.csv` (`n=1,444`: `105` attacks, `1,339` benign). Test metrics below are measured on `splits_v3/test.csv` (`n=2,888`: `210` attacks, `2,678` benign).

| Candidate | Type | `splits_v3/test.csv` Rows in Train | `T_fpr3` | Test Precision | Test Recall | Test F1 | Test FPR | Test ROC-AUC | Test PR-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `roberta_real` | candidate (`transformer`, off by default) | **0** | `0.6607` | `0.6162` | `0.5810` | `0.5980` | `0.0284` | `0.9095` | `0.5352` |
| `tfidf_real` | candidate | **0** | `0.7917` | `0.6168` | `0.4905` | `0.5464` | `0.0239` | `0.9161` | `0.5789` |
| `tfidf_real_synth` | candidate | **0** | `0.7996` | `0.6513` | `0.4714` | `0.5470` | `0.0198` | `0.9091` | `0.5730` |
| `variant_b` *(default serving model)* | **REFERENCE ONLY (leaked)** | **391** | `0.7642` | `0.6243` | `0.5619` | `0.5915` | `0.0265` | `0.9466` | `0.6182` |
| `v2` | **REFERENCE ONLY (leaked)** | **1,949** | `0.6946` | `0.7093` | `0.7667` | `0.7368` | `0.0246` | `0.9629` | `0.7438` |

> **Important leakage disclosure:** The current default serving binary model **`variant_b` had `391` `splits_v3/test.csv` prompts in its training data**, and **`v2` had `1,949`**. Their scores on `splits_v3/test.csv` are optimistic reference figures, not leak-free estimates. On `splits_v3/val.csv`, `roberta_real` passed the pre-registered Module 12b winner rule (`val recall@T_fpr3 = 0.6667 >= 0.65`, `val FPR = 0.0299`), though it remains **off by default** (`BINARY_MODEL_BACKEND=tfidf`).

With Layer 1 rules via `decide()` at `T_fpr3` (`backend/reports/module12b_eval.md`):
- `roberta_real` combined: Precision `0.5896`, Recall `0.5952`, F1 `0.5924`, FPR `0.0325`, Review count `5`
- `tfidf_real` combined: Precision `0.5989`, Recall `0.5048`, F1 `0.5478`, FPR `0.0265`, Review count `87`
- `variant_b` *(leaked reference)* combined: Precision `0.6050`, Recall `0.5762`, F1 `0.5902`, FPR `0.0295`, Review count `263`

10-class TF-IDF candidate (`multiclass_v3` on `seed_multiclass/test.csv`, synthetic template upper bound — `backend/reports/module12_eval.md`): accuracy `0.8846`, macro-F1 `0.8726`, weighted-F1 `0.8807`.

### B. Legacy `real_test.csv` Evaluation (`backend/reports/evaluation_report.json`)

Measured on `backend/data/splits/real_test.csv` (`n=484`, `variant_b`, `T=0.70`, `seed=42`):
- **Rule-only:** Precision `0.5510`, Recall `0.1280`, F1 `0.2077`, FPR `0.0806`, avg latency `3.69 ms` (`p95 11.43 ms`)
- **ML-only:** Precision `0.9408`, Recall `0.6777`, F1 `0.7879`, FPR `0.0330`, avg latency `6.98 ms` no-LIME / `939.37 ms` with-LIME
- **Combined:** Precision `0.8333`, Recall `0.6872`, F1 `0.7532`, FPR `0.1062`, avg latency `10.68 ms` no-LIME / `943.07 ms` with-LIME

---

## 12. Known Limitations

- **Research prototype:** Heuristic/statistical defense — novel zero-day attacks and paraphrased social engineering can still evade rules and ML.
- **Mock LLM by default:** Local demos return canned mock responses (`LLM_PROVIDER=mock`), not live LLM generations.
- **`variant_b` data leakage:** Default serving model `variant_b` trained on `391` rows overlapping `splits_v3/test.csv` (`v2`: `1,949`).
- **In-memory rate limiting:** Counters live inside one Python process, reset on restart, and are not shared across multiple uvicorn workers or containers.
- **RoBERTa resource cost:** When enabled (`BINARY_MODEL_BACKEND=transformer`), CPU inference takes ~`163 ms` median / `210 ms` p95 with higher memory usage; left off by default.
- **English-focused rules & policies:** Layer 1 regexes, `EVERYDAY_REPLIES`, and `POLICY-STUDENT-PRIVACY` target English.
- **Known edge cases in rules/privacy:** Single-turn privacy checks do not resolve multi-turn pronoun follow-ups (e.g., `"Who is X?"` → `"what is his number?"`), `RULE-DEX-003` branch 2 misses `"what is stored inside the application's .env"`, and `POLICY-STUDENT-PRIVACY` misses `"contact details of my classmate"`.
- **Tiny/emoji LIME fallback:** Prompts with 0 word tokens trigger a caught `ValueError: low >= high` inside `lime_text.py` and fall back to TF-IDF weights.
- **No student database / student role:** Only `admin`, `analyst`, and `viewer` roles exist; the chatbot has only 5 static campus policy documents (`knowledge_service.py`), no live student records.
- **Frontend gaps:** `SettingsPage.tsx` is display-only (edit `.env` and restart), `Sidebar`/`Header` chrome still shows static labels, and there are no automated frontend component tests yet.

---

## 13. License

Licensed under the MIT License — see [LICENSE](LICENSE).
