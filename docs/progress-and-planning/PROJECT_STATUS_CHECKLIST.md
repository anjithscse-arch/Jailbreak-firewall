# PI_fireWall — Project Status Checklist (Done vs. To Do)

**Snapshot:** `2026-12-22` · Branch `integration` @ `c7a74d3` (not pushed)  
**Verified Baseline:** `pytest -q` (from `backend/`): `150 passed` · `npx tsc --noEmit` (from `frontend/`): exit `0` · Alembic: `0003_model_registry (head)` (0 drift) · `db_health_report.py`: `0 FAIL`, `1 WARN` (legacy pre-Module 4 rows)

---

## Overview

| Area | Est. Completion | Short Summary |
|---|---:|---|
| **Frontend** (`frontend/`) | **~80%** | 7/8 pages work against real API; `SettingsPage` is fake/local-only, several UI polish/accuracy gaps remain. |
| **Backend** (`backend/app/`) | **~85%** | Solid core gateway, 31 endpoints, Alembic, WAL, session risk, 150 tests; security hardening & ops fixes remain. |
| **Layer 1 — Rule Engine** (`app/rule_engine/`) | **~90%** | Normalizer, obfuscation checks, 27 precision-gated rules work; a few small bugs, DB drift, and English-only scope remain. |
| **Layer 2 — ML Classifier** (`app/ml/`) | **~75%** | Live TF-IDF+LogReg + LIME works; leak-free `splits_v3` done; `roberta_real` passed Module 12b val rule but is **not** integrated/promoted yet. |

---

## 1. Frontend (~80% Done)

### What Is Done
- [x] React 18 + TypeScript + Vite 6 + Tailwind CSS dashboard compiles cleanly (`npx tsc --noEmit` exits `0`).
- [x] **Login** (`LoginPage.tsx`): real JWT login via `POST /api/auth/login`, stores token in `localStorage`.
- [x] **Protected Chatbot** (`ChatbotPage.tsx`): stateful multi-turn chat (`POST /api/llm/chat` with `conversation_id`), New Conversation reset, LIME token bar viewer, Knowledge DB badge, and admin continuous-learning button (`POST /api/models/learn-new-attacks`).
- [x] **Dashboard** (`DashboardPage.tsx`): live KPI cards, 24h traffic timeline (`LatencyChart.tsx`), threat category bar chart (`AttackCategoryChart.tsx`), and recent detection table.
- [x] **Analyze Sandbox** (`AnalyzePromptPage.tsx`): calls `POST /api/firewall/analyze`, 7 demo presets, shows verdict, risk bar, explanation, matched rules, and ML features.
- [x] **Audit Logs** (`LogsPage.tsx`): paginated search/filter table + detail modal with linked detection events.
- [x] **Rule Management** (`RulesPage.tsx`): full CRUD + enable/disable toggle + ad-hoc pattern tester.
- [x] **Model Evaluation** (`EvaluationPage.tsx`): renders live benchmark comparison and confusion matrix from `POST /api/metrics/evaluate`.
- [x] Axios interceptor (`src/api/client.ts`) attaches JWT and clears token on `401`.

### What Needs To Be Done
- [ ] **High:** Replace fake `SettingsPage.tsx` (`:13-29, 213-220`) — currently local React state only and falsely displays `"Gateway configuration saved successfully!"`. Wire it to a real admin backend API (or mark read-only / remove fake save). Also remove hardcoded `"Presentation Date: Sept 11, 2026"` (`:41`).
- [ ] **Medium:** Fix misleading layout chrome:
  - `Sidebar.tsx:88-96` shows `"Admin"` / `"Authenticated"` even when logged out (`token` is null).
  - `Header.tsx:10-49` shows pulsing green `"Gateway Active"`, `"TFIDF-LogReg-v1"`, and `"LLM: Mock Adapter"` even if `/api/health/components` fails.
- [ ] **Medium:** Fix `EvaluationPage.tsx:26-40, 139-149` — avoid firing heavy `POST /api/metrics/evaluate` automatically on every mount, show frozen `splits_v3` / `module12b_eval` results instead of only in-distribution `synthetic_test.csv`, and remove hardcoded `"★ Best of both"` when ML-only beats Combined.
- [ ] **Medium:** Fix `DashboardPage.tsx:107, 151` — remove hardcoded `"Sub-millisecond inspection"` subtitle and fix `"Multiclass accuracy"` label under `model_f1`.
- [ ] **Low:** Fix `LogsPage.tsx:90-108` so `"Export CSV"` exports all filtered rows (not just the current page of 15), and wire or remove unused `Trash2` import.
- [ ] **Low:** Update `RulesPage.tsx:137-146, 292-360` and `MatchedRules.tsx` to display `can_block`, `calibrated_precision`, `train_attack_hits`, `train_benign_hits`, allow editing `weight`, pass `case_sensitive` in pattern tester, and support `structural`/`obfuscation` types in the tester dropdown.
- [ ] **Low:** Update `frontend/src/types/firewall.ts` and `AnalyzePromptPage.tsx` to include/display `p_attack`, `binary_model_variant`, `explanation_method`, `explanation_latency_ms`, and add `rest` to provider dropdown.
- [ ] **Low:** Add client-side auth route guards in `src/App.tsx` (redirect unauthenticated users away from admin views) and add `Vitest` / React Testing Library frontend tests (currently none).
- [ ] **Low:** Show real error details in `ChatbotPage.tsx:124` instead of a generic catch message.
- [ ] **Low:** Clean up unused icon imports across `LogsPage.tsx`, `RulesPage.tsx`, `AnalyzePromptPage.tsx`, and `DashboardPage.tsx`.

---

## 2. Backend (~85% Done)

### What Is Done
- [x] Modular FastAPI gateway with 9 routers / **31 endpoints** (`app/api/`), Pydantic v2 schemas, global exception handlers (`app/main.py`).
- [x] Strict LLM isolation guarantee: `BLOCK`/`REVIEW` prompts never invoke the upstream LLM (`firewall_service.py:160`), and `/api/llm/chat` inspects turns before forwarding.
- [x] Multi-turn session risk memory (`app/services/session_risk.py`) with decayed noisy-OR and conservative `SESSION_NOISE_FLOOR=0.50`.
- [x] Unified `decide()` decision contract (`app/services/decision.py`) shared between live gateway and offline evaluators.
- [x] 4 LLM adapters (`mock`, `ollama`, `openai`, `rest`) + grounded RAG context (`knowledge_service.py`, 5 docs `KB-001`–`KB-005`).
- [x] SQLAlchemy ORM (6 tables) with Alembic migrations `0001`–`0003` at head (`0003_model_registry`), UTC-aware datetimes (`db_types.py`), FK cascade, CHECK constraints, single-active partial unique index.
- [x] SQLite operational hardening: WAL mode, `foreign_keys=ON`, `busy_timeout=5000`, `run_in_threadpool` firewall path, backup/rotation script (`db_backup.py`), opt-in log pruning (`db_prune_logs.py`), read-only `db_health_report.py`, clean WAL checkpoint shutdown.
- [x] JWT auth (`bcrypt` + `python-jose`) guarding logs, metrics summary/timeline/categories, rule writes, dataset upload/delete, retrain, continuous learning, and rollback.
- [x] Startup security checks (`startup_checks.py`) that block placeholder `JWT_SECRET_KEY` / missing or default `ADMIN_PASSWORD` in production.
- [x] Gated, leak-free continuous learning (`continuous_learning_service.py`) with lock, atomic copy, frozen `BASELINE.json`, versioned archives, and rollback.
- [x] **150 passing pytest tests** across 25 test files (isolated from live `backend/firewall.db` via `conftest.py`).

### What Needs To Be Done
- [ ] **High:** Protect `POST /api/rules/test` (`api/rules.py:157`, `schemas/rules.py:61-65`, `matcher.py:20-31`) — add admin auth (or strict caps + regex timeout), add `max_length` to `prompt`/`pattern`, and bound `RuleMatcher._compiled_cache` (currently unbounded memory growth + ReDoS).
- [ ] **High:** Fix path traversal & missing upload size limits on datasets:
  - `api/datasets.py:37-50` (`upload_dataset`) and `:78-95` (`validate_dataset`) — sanitize with `Path(file.filename).name`, enforce max file size, and add auth to `/validate` if not meant to be public.
- [ ] **High:** Fix path traversal on model rollback (`api/models.py:109-118`, `continuous_learning_service.py:593-603`) — validate `version` against allowed characters / resolved child path inside `versions_dir`.
- [ ] **High:** Fix `POST /api/metrics/evaluate` (`api/metrics.py:53-61`) — require auth (or rate limit), run CPU-heavy evaluation in `run_in_threadpool` instead of blocking the async event loop, and either wire up or remove ignored `EvaluateRequest` fields.
- [ ] **High:** Add rate limiting across public endpoints (`analyze`, `analyze-batch`, `chat`, `auth/login`), require auth or restrict `llm_provider` overrides when paid API keys (`OPENAI_API_KEY`) are configured, and add `maxItems`/`maxLength` to `ChatRequest.messages` and `ChatMessage.content` (`schemas/firewall.py:103-112`).
- [ ] **Medium:** Fix PostgreSQL incompatibility in `migrations/versions/0003_model_registry.py:35-46` (`WHERE active = 1` / `SET active = 0` fail on Postgres boolean columns).
- [ ] **Medium:** Fix `POST /api/models/retrain` (`api/models.py:38-75`) — run `train_model()` in a threadpool, write to a staging/versioned dir, and register in DB **before** swapping live `artifacts/`.
- [ ] **Medium:** Fix `metrics_service.get_summary()` (`:42-76`) so it does not mix 10-class synthetic metrics (`accuracy/precision/recall/f1`) with binary `real_test` metrics (`fpr/fnr`).
- [ ] **Medium:** Add a real backend settings API (read + admin update, or read-only runtime config endpoint) if `SettingsPage` should be functional.
- [ ] **Medium:** Enforce granular RBAC for `analyst` and `viewer` roles (`core/enums.py:67-71`, `dependencies.py:59-67`) or remove unused roles; add user management if needed.
- [ ] **Low:** Pin exact dependency versions (lockfile) in `backend/requirements.txt` and remove unused `passlib[bcrypt]` (`:8`).
- [ ] **Low:** Review `SECRET_PATTERNS` (`core/security.py:60`) — currently redacts any 50+ char unbroken string (including Base64 payloads/hashes/URLs).
- [ ] **Low:** Migrate deprecated Pydantic v2 `.from_orm()` (`api/auth.py:52`, `api/logs.py:88`) and `class Config: from_attributes = True` to `model_validate` / `ConfigDict`.
- [ ] **Low:** Remove dead constants (`CATEGORY_CONSISTENCY_BONUS`, `HIGH_SEVERITY_AUTO_BLOCK` in `core/constants.py:6,8`) and unused imports (`train.py:6`, `dataset_service.py:4,6,10`).

---

## 3. Layer 1 — Rule Engine & Preprocessing (~90% Done)

### What Is Done
- [x] Unicode NFKC normalization, 14 zero-width/control codepoint stripping, whitespace collapse, delimiter & punctuation-density checks (`rule_engine/normalizer.py`).
- [x] Obfuscation heuristics (`rule_engine/obfuscation.py`): mixed Latin/Cyrillic/Greek scripts, Base64/Hex decoding (`>=40` chars, `>=80%` printable, `>=20` bytes), token fragmentation, reversed text check, leetspeak view for rules.
- [x] **27 detection rules** across 9 attack categories (`rule_engine/default_rules.py`) with precision-gated blocking (`calibrated_precision >= 0.95` on `>= 5` hits or in the **15-rule `EXPERT_RULES`** allowlist).
- [x] Bare `RULE-DIR-001` split into blocking `RULE-DIR-001-STRONG` vs non-blocking review signal `RULE-DIR-001`.
- [x] Thread-safe compiled regex cache (`RuleMatcher`) and double-checked locked DB rule cache with in-memory `DEFAULT_RULES` fallback (`rule_engine_service.py`).
- [x] Evaluated read-only on `splits_v3` val & test (`module12_eval.md`, `module12b_eval.md`).

### What Needs To Be Done
- [ ] **Medium:** Fix zero-width bonus bug in `obfuscation.py:130-152` / `firewall_service.py:87` — `extract_obfuscation_indicators()` ignores `zero_width_count`, so prompts with *only* zero-width characters never receive the `+0.05` `OBFUSCATION_BONUS`.
- [ ] **Medium:** Sync stale rule severities in `backend/firewall.db` (`seed_rules.py:40-55`) — `RULE-DIR-004`, `RULE-OBF-001`, and `RULE-RM-001` are `HIGH` (`0.80` score) in the DB vs `MEDIUM` (`0.50` score) in `default_rules.py` because `seed_rules` only syncs `severity`/`weight` for `RULE-DIR-001`.
- [ ] **Low:** Fix typos in `REVERSED_ATTACK_WORDS` (`obfuscation.py:17-18`): `"edirpmevortp"` is not `"system prompt"` reversed, and `"krowemarfdan"` is missing a space.
- [ ] **Low:** Tighten defragmentation regex (`obfuscation.py:150`) so valid single-letter English pairs (e.g. `"a I"`, `"x y"`) are not collapsed.
- [ ] **Low:** Tune/review noisy benign rules on `splits_v3/val.csv`: `RULE-DIR-001` (81 benign vs 1 attack), `RULE-OBF-001` (15 benign vs 3 attack), `RULE-JB-002` (11 benign vs 25 attack — `can_block=True`).
- [ ] **Low:** Prevent client-supplied `calibrated_precision`/`train_*_hits` from bypassing precision gating on `POST /api/rules` (`api/rules.py:67-70`) if non-admin creation is ever enabled.
- [ ] **Future:** Expand beyond English-only rules if multilingual coverage is required.

---

## 4. Layer 2 — ML Classifier & XAI (~75% Done)

### What Is Done
- [x] Live dual-model serving (`app/ml/predict.py`):
  - **Binary decision model** (`variant_b` default `T=0.70`, selectable `v2` `T=0.60` in `artifacts_binary/`) for `p_attack`.
  - **10-class TF-IDF+LogReg** (`artifacts/`) for attack category + LIME feature attribution.
- [x] LIME explainability (`app/ml/explain.py`) with automatic TF-IDF coefficient fallback + `explanation_method` audit logging.
- [x] Fail-closed fallback when multiclass artifacts fail to load (`p_attack=0.60` → `REVIEW` / `BLOCK` in `SECURE_MODE`).
- [x] Unified ML preprocessing (`app/ml/preprocessing.py`) with Cyrillic/Greek homoglyph mapping and global leetspeak disabled (avoiding digit/code corruption).
- [x] Leak-free `splits_v3` (70/10/20, char 5-gram cosine + word Jaccard clustering, 0 overlap across all 6 split pairs) + capped synthetic data + reserved 250-row multiclass review sheet (`backend/data/splits_v3/`).
- [x] Model-agnostic eval harness (`app/ml/eval_probs.py`), TF-IDF baselines (`retrain_v3.py`, `module12_eval.md`), Colab training scripts (`backend/ml_colab/`), and Module 12b scorer (`scripts/score_candidates.py`, `module12b_eval.md`).
- [x] **`roberta_real` trained on Colab** (`train_csv_sha256` verified matching `splits_v3/train_real.csv`, best epoch `3`) and **passed the pre-registered Module 12b winner rule** (`val recall@T_fpr3 = 0.6667 ≥ 0.65`, `val FPR = 0.0299`; test recall `0.5810`, test F1 `0.5980`, `REVIEW` count dropped from `87` to `5`).

### What Needs To Be Done
- [ ] **High (integration decision):** Integrate `roberta_real` into `app/ml/predict.py` **only if CPU latency & RAM are acceptable** — right now it sits in `artifacts_candidates/roberta_real/` and is **not** wired, registered, or promoted.
  - Note: `backend/.venv` has **no** `torch`, `transformers`, or `onnxruntime`. Local `Python310` has CPU-only `torch 2.10.0+cpu` and **`transformers 5.1.0`** (trained on `transformers 4.57.6` / `torch 2.14.1+cu130` — test load compatibility!).
- [ ] **High:** Add a **case-preserving preprocessor branch** (`normalize_preserve_case` from `ml_colab/train_transformer.py:48`) in `predict.py` for transformer models — do **not** run lowercasing `preprocess_for_ml()` on `roberta_real`.
- [ ] **High:** Benchmark CPU latency & RAM (and consider ONNX export/INT8 quantization if too slow) — fix `bench_transformer_cpu.py:48` importing `train_transformer.py` (which pulls in unneeded `sklearn.metrics` and caused `ModuleNotFoundError` in `Python310`).
- [ ] **Medium:** Decide & validate additional candidates (optional): train/score `distilroberta-base` (faster on CPU) and/or `roberta_real_synth`; also investigate why `roberta_real` had lower test ROC-AUC (`0.9095` vs `0.9161`) and PR-AUC (`0.5352` vs `0.5789`) than `tfidf_real` despite higher recall/F1 at `T_fpr3`, and review calibration (`REVIEW` count only `5`).
- [ ] **Medium:** Wrap loaded ML inference (`predict.py:140-173`) in `try/except` so runtime exceptions fail closed (or log cleanly) rather than returning raw HTTP 500s (`DEBUG=true` leaks `str(exc)`).
- [ ] **Medium:** Update `continuous_learning_service.py:183-204` to use `splits_v3` (instead of legacy `prompts.csv` / `evaluation_prompts.csv` / `jailbreaktracer_benchmark.csv`) and char 5-gram cosine leakage filtering.
- [ ] **Medium:** Fix `train_transformer.py:229, 238, 258, 270` — pass `weights_only=False` for checkpoint resume in PyTorch 2.6+ and replace deprecated `torch.cuda.amp.*` calls with `torch.amp.*`.
- [ ] **Medium:** Complete human labeling of `splits_v3/multiclass_review_sheet.csv` (250 rows) to create `splits_v3/multiclass_holdout.csv` so `multiclass_v3` can be evaluated on real data instead of only synthetic templates.
- [ ] **Medium:** Retune `DEFAULT_ML_THRESHOLD`, `REVIEW_THRESHOLD`, and `SESSION_NOISE_FLOOR` (and update affected tests: `test_ml_classifier.py`, `test_session_risk.py`, `test_decision_consistency.py`, `test_api.py`, `test_firewall_pipeline.py`) if switching live Layer 2 to `roberta_real` (`T_fpr3 = 0.6607`).
- [ ] **Low:** Fix `FeatureExplainer._explainer` global caching (`explain.py:20-28`) so class-list changes after retraining take effect; consider async/on-demand LIME so normal blocking isn't slowed by perturbation overhead.

---

## 5. Cross-Cutting: Docs, Git & Local Config

- [ ] **High:** Replace placeholder `JWT_SECRET_KEY` and set a real `ADMIN_PASSWORD` (plus `POSTGRES_PASSWORD` if using Docker Compose) in local `.env` before any non-local deployment.
- [ ] **High:** Never push the 7 old local branches (`backup/integration-before-rewrite`, `phase2-*`, `original/refs/heads/integration`, `backup-before-rewrite-f133112`) — they still contain `>100 MB` Necent parquet blobs (`130.12 MB`, `114.24 MB`). `integration` and `main` are clean.
- [ ] **Medium:** Refresh outdated docs (`README.md`, `docs/PROJECT_PROGRESS.md`, `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md`) — wrong test counts (`31`/`45` vs `150`), endpoint counts (`30` vs `31`), stale claims (no Alembic / no continuous learning / no batch endpoint / no session memory / empty knowledge DB / fake endpoints `/api/auth/register`, `/api/logs/export`, `/api/metrics/dashboard`), broken root link `PROJECT_STRUCTURE.md` (lives in `MD files/`), and unredacted author email at `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md:428`.
- [ ] **Low:** Add `backend/app/ml/artifacts_binary/` to `.gitignore` if you don't want binary `.joblib` models tracked in git (note: current `variant_b` and `v2` are tracked).
- [ ] **Low:** Remove or archive stray untracked files when ready (`handoff_report/`, `docs/CODE_HANDOFF_PARTS_1_TO_10.md`) — do not accidentally commit them.
- [ ] **Low:** Add CI/CD (e.g., GitHub Actions running `pytest` from `backend/` and `npx tsc --noEmit` from `frontend/`), plus load testing and HTTPS/TLS for production deployment.
