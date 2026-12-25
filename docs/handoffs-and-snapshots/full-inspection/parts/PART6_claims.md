# PART 6 — Claims in Docs Not Supported by Code or Reports

## A. `docs/PROJECT_PROGRESS.md` (Last Updated: Oct 23, 2026 — severely stale)

| Doc Claim | Reality in Code / DB / Reports | Evidence |
|---|---|---|
| `POST /api/auth/register` exists | **Does NOT exist**; only `POST /api/auth/login` and `GET /api/auth/me` | `backend/app/api/auth.py` |
| `/api/firewall/analyze`, `/api/llm/chat`, `/api/datasets`, `/api/models`, `GET /api/rules` require Auth | **FALSE** — all are **public** (17/31 endpoints have no auth) | `api/firewall.py`, `api/llm.py`, `api/datasets.py`, `api/models.py`, `api/rules.py` |
| `GET /api/logs/export` exists | **Does NOT exist**; CSV export is client-side only on the current page (max 15 rows) | `api/logs.py`, `LogsPage.tsx:90-108` |
| `GET /api/metrics/dashboard` exists | **Does NOT exist**; actual paths are `/summary`, `/timeline`, `/categories`, `/evaluate` | `api/metrics.py` |
| `31 / 31` passing tests across 6 files | Actual: **149 passed in 22.38s** across **24** `test_*.py` files | `pytest -q` (Part 1) |
| Risk formula includes `B_consensus = +0.05`; `REVIEW` is `0.50–0.69` on `risk_score` | `decision.py` has **no** `B_consensus` (`CATEGORY_CONSISTENCY_BONUS` is unused dead code); thresholds apply to `p_attack` and `session_risk`, not `risk_score` | `services/decision.py:72-104`, `core/constants.py:6` |
| `firewall_service.py` is 290 lines; `default_rules.py` has 18+ rules | Actual: `firewall_service.py` = **257 lines**; `default_rules.py` = **27 rules** | File read / DB copy |
| Tables `rules`, column `User.hashed_password`, `PromptRecord.prompt`, `Rule.is_enabled` | Actual: table `detection_rules`, column `users.password_hash`, `prompt_records.redacted_prompt` (no raw `prompt` col), `detection_rules.enabled` | DB schema DDL (Part 5) |
| "Alembic is not configured / tables created via `create_all()`" | **FALSE** — Alembic IS configured and live DB is at `0003_model_registry (head)` with 0 drift | `alembic current`, `alembic check` (Part 1) |
| "Continuous learning isn't wired to actual retraining triggers" | **FALSE** — `continuous_learning_service.py` IS wired to `POST /api/models/learn-new-attacks` and `POST /api/models/rollback/{version}` | `api/models.py:88,109` |
| "Knowledge base has no content populated" | **FALSE** — `DEFAULT_KNOWLEDGE_DOCS` contains 5 hardcoded documents (`KB-001`–`KB-005`) | `services/knowledge_service.py:14-40` |
| "No batch endpoint" | **FALSE** — `POST /api/firewall/analyze-batch` exists (max 50 prompts) | `api/firewall.py:25` |
| "No multi-turn session memory" | **FALSE** — `services/session_risk.py` implements decayed noisy-OR multi-turn memory used by `firewall_service.py` and `/api/llm/chat` | `services/session_risk.py` |
| "Only 2 commits in the repository" | **FALSE** — **41 commits** on `HEAD` (`integration`) | `git rev-list --count HEAD` |
| "`SettingsPage` tunes thresholds/provider/secure mode" | **FALSE** — UI is local state only; never calls backend | `SettingsPage.tsx:13-29` |
| "Sub-0.05ms rule latency" for production | Production `evaluation_report.json` reports `3.69 ms` avg rule-only latency on `real_test.csv` (`0.25 ms` on `synthetic_test.csv`); `0.0497 ms` was standalone `Anjith_Rule_Engine` | `evaluation_report.json` |
| `Python 3.12+` | Local `backend/.venv` is **Python 3.11.9** | Part 1 |
| "`/api/llm/chat` bypasses firewall, for testing" (Section 10 table) | **FALSE** — `/api/llm/chat` enforces firewall inspection on user turns before forwarding | `api/llm.py:14-67` |

## B. `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md` (Snapshot: Dec 15, 2026 `b392ac4`)

| Doc Claim | Reality in Code / DB / Reports | Evidence |
|---|---|---|
| Status as of Dec 15, 2026 (`HEAD` `b392ac4`), **24 commits**, **30 FastAPI endpoints**, **45 tests across 8 files** | Outdated: `HEAD` is `e6df9e6` (Dec 21, 2026), **41 commits**, **31 endpoints**, **149 tests across 24 `test_*.py` files** (note `b392ac4` still exists in rewritten/old branch history) | Part 1, Part 5 |
| "Preprocessor strips `​`, adds `+0.05` `OBFUSCATION_BONUS`" (Slide 5 & Slide 10) | **FALSE in code** — `extract_obfuscation_indicators()` in `obfuscation.py:130-152` never checks `zero_width_count`; prompts with *only* zero-width chars get `obfuscation_indicators=[]` and **+0.00** bonus | `services/firewall_service.py:87`, `rule_engine/obfuscation.py:130-152` |
| "Alembic migrations ... Planned Jan–Feb 2027" (Slide 8 & 13) | Already implemented (`0001`–`0003`, live DB at head) | Part 1 |
| "True Session-Level Multi-Turn Risk Memory ... Future Work" (Slide 13) | Already implemented (`session_risk.py` + stateful `/api/llm/chat`) | `services/session_risk.py`, commit `9d7259f` |
| "All 6 split pairs zero overlap" in `splits_v2` | Matches `layer2_report.json` (`all_pairs_zero_overlap: true`, `variant_b_train_exact_norm_overlap_with_test_v2: 337`). `test_v2`, `legacy_test`, `real_test` metrics quoted in Slide 10 match `evaluation_report.json` and `layer2_report.json`. | Part 6, `layer2_report.json` |
| "27 rules, 15 expert rules" | Verified exact (27 rules in DB & `default_rules.py`; 15 entries in `EXPERT_RULES`). | Part 5 |
| "`/api/llm/chat` auto-escalates `REVIEW` to `BLOCK`" | Slightly imprecise: returns `blocked=True` with `firewall.decision == "REVIEW"` (never calls LLM), rather than rewriting `decision` to `"BLOCK"`. | `api/llm.py:48-58` |
| "`SettingsPage` ... System configuration" | Implies live config UI; actually 100% fake local state. | `SettingsPage.tsx` |
| "`b392ac4` / `e6276f1` / `d380e0f`..." commit hashes | All 14 PPT-cited hashes exist in local repo objects, though rewritten `integration` history changed some commit SHAs (e.g., Dec 15 commits are now `5b464b4`, `8347406`). | `extra_checks.txt` |
| Omits `splits_v3` & Module 12 TF-IDF baselines | Newer `module12_eval.md` shows `tfidf_real` (`0.5464` F1 at `T_fpr3`) & `tfidf_real_synth` (`0.5470` F1) on leak-free `splits_v3/test.csv` (`n=2,888`), and `variant_b`/`v2` had **391** and **1,949** test rows in train respectively! | `module12_eval.md` |
