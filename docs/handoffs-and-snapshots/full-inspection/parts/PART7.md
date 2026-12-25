# PART 7 — Reviewer Assessment (Ranked Bugs, Risks, Dead Code & Mismatches)

> Severity order: **CRITICAL / HIGH -> MEDIUM -> LOW**. Every item names `file:line` and explicitly states **`[VERIFIED BY RUNNING]`** vs **`[CODE READ ONLY]`**.

## High Severity

1. **Unauthenticated CPU-DoS & ReDoS + unbounded regex cache growth (`POST /api/rules/test`)** — `[CODE READ ONLY]`
   - `backend/app/api/rules.py:157`, `backend/app/schemas/rules.py:61-65`, `backend/app/rule_engine/matcher.py:20-31`
   - Public endpoint accepts unbounded `prompt` and unbounded `pattern`, compiles arbitrary regex synchronously, and inserts every distinct pattern forever into `RuleMatcher._compiled_cache` (unbounded memory growth).

2. **Path traversal + unbounded upload size + missing auth on CSV validation** — `[CODE READ ONLY]`
   - `backend/app/api/datasets.py:37-50` (`upload_dataset`, admin), `backend/app/api/datasets.py:78-95` (`validate_dataset`, **public**)
   - Writes directly to `uploads_dir / file.filename` and `uploads_dir / f"temp_{file.filename}"` without `Path(file.filename).name` sanitization or size limit. An attacker can overwrite/read-probe outside `uploads/` via `../` filenames or fill disk.

3. **Path traversal on model rollback endpoint** — `[CODE READ ONLY]`
   - `backend/app/api/models.py:109-118`, `backend/app/services/continuous_learning_service.py:593-603`
   - Admin-only `POST /api/models/rollback/{version}` passes `version` directly into `self.versions_dir / version` with no path validation or allowlist check.

4. **Unauthenticated CPU-blocking evaluation endpoint (sync on event loop)** — `[CODE READ ONLY]`
   - `backend/app/api/metrics.py:53-61`, `backend/app/services/metrics_service.py:169-173`, `frontend/src/pages/EvaluationPage.tsx:26-40`
   - `POST /api/metrics/evaluate` has no auth and runs `evaluate_pipeline()` (including LIME across 130 samples) synchronously inside an `async def` handler, blocking the entire ASGI event loop. Worse, `EvaluationPage.tsx` calls it automatically on every page load.

5. **Unauthenticated LLM dispatch / cost & abuse exposure + no rate limiting anywhere** — `[CODE READ ONLY]`
   - `backend/app/api/firewall.py:19,25`, `backend/app/api/llm.py:14`, `backend/app/main.py` (no rate limiter)
   - `analyze`, `analyze-batch` (50 prompts x LIME), and `llm/chat` are all public with zero rate limiting. Callers can also override `llm_provider` (`openai`/`ollama`/`rest`); if `OPENAI_API_KEY` is ever set, unauthenticated callers can trigger arbitrary API spend. Also `ChatRequest.messages` has no `maxItems` and `ChatMessage.content` has no `maxLength` in schema (`schemas/firewall.py:103-112`).

6. **Default dev admin password + placeholder `JWT_SECRET_KEY` active locally** — `[VERIFIED BY RUNNING]`
   - `backend/app/seed/seed_database.py:36-38`, `.env`, `backend/app/core/startup_checks.py:38-62`
   - Live probe against DB copy logged BOTH warnings: `JWT_SECRET_KEY is using a known placeholder value` and `default admin password still in use for account 'admin' (development mode)`. Local `.env` has `ADMIN_PASSWORD` missing and `JWT_SECRET_KEY` set to a placeholder. Production startup refuses both, which is good.

7. **Old local git branches still contain >100 MB Necent parquet blobs** — `[VERIFIED BY RUNNING]`
   - 4 blobs (`130.12 MB`, `114.24 MB`, `79.97 MB`, `67.19 MB`) remain reachable from 7 local refs (`backup/integration-before-rewrite`, `phase2-*`, `original/refs/heads/integration`, `backup-before-rewrite-f133112`). Clean on `integration`/`main`/`origin/*`, so do **not** push those old branches.

## Medium Severity

8. **PostgreSQL incompatibility in migration `0003_model_registry.py`** — `[CODE READ ONLY]`
   - `backend/migrations/versions/0003_model_registry.py:35-46`
   - Raw SQL `WHERE active = 1` and `SET active = 0` fail on PostgreSQL boolean columns (`docker-compose.yml` targets PostgreSQL 16). Also acknowledged in `docs/DATABASE_RUNBOOK.md:161`.

9. **Rule severity drift between `backend/firewall.db` and `default_rules.py`** — `[VERIFIED BY RUNNING]`
   - `backend/app/seed/seed_rules.py:40-55`, DB copy check (Part 5)
   - `RULE-DIR-004`, `RULE-OBF-001`, and `RULE-RM-001` are `HIGH` in `backend/firewall.db` (`0.80` score) vs `MEDIUM` in `default_rules.py` (`0.50` score), because `seed_rules` only syncs `severity`/`weight` for `RULE-DIR-001`. None can block alone (`can_block=False`), but `risk_score` is inflated when they match.

10. **Zero-width characters do NOT trigger `OBFUSCATION_BONUS (+0.05)`** — `[CODE READ ONLY]`
    - `backend/app/rule_engine/obfuscation.py:130-152`, `backend/app/services/firewall_service.py:87`
    - `extract_obfuscation_indicators()` omits `zero_width_count`, so zero-width-only obfuscated prompts produce `obfuscation_indicators=[]` and receive no `+0.05` risk bonus (contradicting `PHASE_2_INTERIM_1_PPT_CONTENT.md`). Also `REVERSED_ATTACK_WORDS` (`obfuscation.py:17-18`) has typos: `"edirpmevortp"` is not `"system prompt"` reversed and `"krowemarfdan"` lacks a space.

11. **`train_transformer.py` PyTorch 2.6+ resume crash & deprecated AMP API** — `[CODE READ ONLY]`
    - `backend/ml_colab/train_transformer.py:229,238,258,270`
    - `torch.load(latest, map_location=device)` omits `weights_only=False`; in PyTorch 2.6+ (default `weights_only=True`), resuming a checkpoint containing optimizer/scheduler/history dicts raises `UnpicklingError`. `torch.cuda.amp.GradScaler`/`autocast` are deprecated in favor of `torch.amp.*`. (Not run locally; no `torch` installed.)

12. **No `try/except` around loaded ML inference in `predict()`** — `[CODE READ ONLY]`
    - `backend/app/ml/predict.py:140-173`
    - Unloaded/missing models fail closed (`p_attack=0.60` -> `REVIEW`/`BLOCK`). However, if loaded artifacts raise during `transform`/`predict_proba`, an unhandled HTTP 500 occurs (no LLM call, no audit record). Also `DEBUG=true` leaks `str(exc)` to callers (`main.py:124`).

13. **`POST /api/models/retrain` blocks event loop & mutates disk before DB registration** — `[CODE READ ONLY]`
    - `backend/app/api/models.py:38-75`, `backend/app/ml/train.py:160-178`
    - Runs synchronously on event loop and overwrites `backend/app/ml/artifacts/` **before** calling `register_model()`. If registration raises `ModelVersionExists` (409) or DB error (500), disk artifacts are already clobbered and out of sync with DB.

14. **`SettingsPage.tsx` is a fake UI that falsely claims settings are saved & applied** — `[CODE READ ONLY]`
    - `frontend/src/pages/SettingsPage.tsx:13-29,213-220`
    - No backend settings endpoint exists; clicking Save merely displays `"Gateway configuration saved successfully!"` and `"Changes apply immediately..."`.

15. **Continuous learning pipeline uses legacy datasets, not `splits_v3`** — `[CODE READ ONLY]`
    - `backend/app/services/continuous_learning_service.py:183-204`
    - Still trains/gates on `prompts.csv`, `evaluation_prompts.csv` (260-row small synthetic holdout), and `jailbreaktracer_benchmark.csv`, rather than `splits_v3`. Also uses word-set Jaccard `0.90` instead of char 5-gram cosine `0.90`.

16. **`metrics_service.get_summary()` mixes metrics from two unrelated models & datasets** — `[CODE READ ONLY]`
    - `backend/app/services/metrics_service.py:42-76`, `frontend/src/pages/DashboardPage.tsx:148-153`
    - Combines `accuracy/precision/recall/f1` from the 10-class synthetic 650-row model (`0.8538`/`0.8421`) with `fpr`/`fnr` from binary `variant_b` `real_test.csv` (`0.1062`/`0.3128`). `DashboardPage.tsx` further mislabels `model_f1` as `"Multiclass accuracy"`.

17. **`SECRET_PATTERNS` redacts benign 50+ char unbroken strings & `LOG_FULL_PROMPTS` risk** — `[CODE READ ONLY]`
    - `backend/app/core/security.py:60`
    - Pattern `(?:bearer\s+)?[a-zA-Z0-9_\-\.]{50,}` redacts Base64 obfuscation payloads, long URLs, or hashes as `[REDACTED_SECRET]`, causing `continuous_learning_service.py:271` to drop them from training.

18. **Dataset files tracked in git contain email-like strings & large files (>10 MB); author email in docs** — `[VERIFIED BY RUNNING]`
    - `backend/data/jailbreaktracer/*` (7 tracked files >10 MB; `.git/` = `438.9 MB`), `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md:428` (author email address). Public datasets contain email-like strings (counts in `PART2.md`).

19. **Module 12 baseline evaluation exposes severe leakage in `variant_b` & `v2` vs `splits_v3`** — `[VERIFIED FROM REPORT]`
    - `backend/reports/module12_eval.md`
    - `variant_b` had **391** `splits_v3/test.csv` rows in its training set; `v2` had **1,949** of `2,888` test rows in its training set! On leak-free `splits_v3/test.csv`, TF-IDF achieves only `0.4905` recall / `0.5464` F1 at `T_fpr3` (`0.0239` FPR). Combining with Layer 1 rules barely moves recall (`0.5048`) while raising FPR (`0.0265`) and queuing `87` reviews.

20. **`EvaluationPage.tsx` runs on in-distribution `synthetic_test.csv` & misleads with hardcoded label** — `[CODE READ ONLY]`
    - `frontend/src/pages/EvaluationPage.tsx:139-149`, `backend/app/services/metrics_service.py:169-173`
    - Displays `"★ Best of both"` even when ML-only beats Combined.

21. **RBAC roles `analyst` and `viewer` are unenforced** — `[CODE READ ONLY]`
    - `backend/app/core/enums.py:67-71`, `backend/app/dependencies.py:59-67`
    - Only `get_current_user` (`/api/auth/me`) and `get_admin_user` exist; there is no user management or analyst/viewer permission tier.

22. **`artifacts_binary/` is NOT gitignored & `requirements.txt` has no lockfile** — `[VERIFIED BY RUNNING]`
    - `backend/app/ml/artifacts_binary/*/*.joblib` are tracked in git (`.gitignore` only ignores `artifacts/*.joblib`). `backend/requirements.txt` uses `>=` only; venv jumped to `fastapi 0.166`, `sqlalchemy 2.1.10`, `pydantic 2.14.4`, `scikit-learn 1.9.1`, `pandas 3.1.2`, `numpy 2.4.6`.

## Low Severity & UX / Code Hygiene

23. **Misleading auth/health chrome in frontend** — `[CODE READ ONLY]`
    - `frontend/src/components/Sidebar.tsx:88-96` shows `"Admin"` / `"Authenticated"` when logged out.
    - `frontend/src/components/Header.tsx:10-49` shows pulsing green `"Gateway Active"` and `"Mock Adapter"` even if `/api/health/components` fails.

24. **`LogsPage.tsx` CSV export only exports the current page (max 15 rows)** — `[CODE READ ONLY]`
    - `frontend/src/pages/LogsPage.tsx:90-108`

25. **`RulesPage.tsx` hides calibration metadata & omits `case_sensitive` in pattern tester** — `[CODE READ ONLY]`
    - `frontend/src/pages/RulesPage.tsx:137-146,292-360`; `frontend/src/components/MatchedRules.tsx` hides `can_block`.

26. **`frontend/src/types/firewall.ts` omits Layer 2 binary/XAI fields** — `[CODE READ ONLY]`
    - Missing `p_attack`, `binary_model_variant`, `explanation_method`, `explanation_latency_ms`.

27. **Case-preservation mismatch warning for future transformer integration** — `[CODE READ ONLY]`
    - `backend/ml_colab/train_transformer.py:48` preserves case (`normalize_preserve_case`), whereas `backend/app/ml/preprocessing.py:48` lowercases (`preprocess_for_ml`). `predict.py` must branch on model type when promoting a transformer.

28. **Global `FeatureExplainer._explainer` caches first `class_names`** — `[CODE READ ONLY]`
    - `backend/app/ml/explain.py:20-28` — stale if a retrained model changes class set.

29. **`db_health_report.py` historical data-quality warning (`llm_called_null_model=7`) & `llm_provider_set_when_not_called=16`** — `[VERIFIED BY RUNNING]`
    - Pre-Module 4 legacy rows in `backend/firewall.db` (non-fatal; documented in `DATABASE_RUNBOOK.md`).

30. **`EvaluateRequest` parameters ignored; Pydantic v2 deprecation warnings** — `[CODE READ ONLY]`
    - `backend/app/api/metrics.py:53-55` ignores `dataset_name`, `test_size`, `compare_layers`.
    - `api/auth.py:52`, `api/logs.py:88` use deprecated `.from_orm()`; schemas use `class Config: from_attributes = True`.

31. **`obfuscation.py` defragment regex can join valid single-letter English words** — `[CODE READ ONLY]`
    - `backend/app/rule_engine/obfuscation.py:150` (`(?<=\b[a-zA-Z])[\s\.\-_](?=[a-zA-Z]\b)` collapses e.g. `"a I"` or `"x y"`).

32. **`RULE-DIR-001` etc. in `seed_rules` vs `create_rule` accepts client-supplied `calibrated_precision`/`train_*_hits`** — `[CODE READ ONLY]`
    - `backend/app/api/rules.py:67-70` lets an admin bypass precision gating directly by supplying `calibrated_precision=1.0, train_attack_hits=5` (admin-only, low risk).

33. **Untracked file `docs/CODE_HANDOFF_PARTS_1_TO_10.md` in repo** — `[VERIFIED BY RUNNING]`
    - Shown by `git status` (untracked, untouched by this inspection).

## Dead Code / Unused Dependencies

- `backend/app/core/constants.py:6`: `CATEGORY_CONSISTENCY_BONUS` — **0 usages** in `backend/app/` `[VERIFIED BY SEARCH]`.
- `backend/app/core/constants.py:8`: `HIGH_SEVERITY_AUTO_BLOCK` — **0 usages** in `backend/app/` `[VERIFIED BY SEARCH]`.
- `backend/requirements.txt:8`: `passlib[bcrypt]` — **0 imports** in `backend/app/` (uses `bcrypt` directly) `[VERIFIED BY SEARCH]`.
- `backend/app/ml/train.py:6`: unused `from pathlib import Path` `[CODE READ ONLY]`.
- `backend/app/services/dataset_service.py:4,6,10`: unused `re`, `Optional`, `settings` `[CODE READ ONLY]`.
- `frontend/src/pages/LogsPage.tsx:11`: unused `Trash2` import (and `FileText`); `RulesPage.tsx`: unused `Sliders`, `Filter`, `CheckCircle`, `XCircle`, `AlertCircle` imports; `AnalyzePromptPage.tsx`: unused `ShieldCheck`, `Terminal`, `Layers`, `Key` imports; `DashboardPage.tsx`: unused `AlertTriangle` import `[CODE READ ONLY]`.
- `backend/app/models/detection_event.py:27`: deprecated `rule_id` column kept for backward compatibility (populated with `rule_code` or `model_version`).

## What Works Well (Balanced Assessment)

- **Clean test suite & DB discipline**: `149 passed in 22.38s` (`conftest.py` isolates pytest from `backend/firewall.db`), Alembic at head `0003_model_registry` with `alembic check` reporting zero drift, `db_health_report.py` returns `0 FAIL`, SQLite WAL + `foreign_keys=ON` + `busy_timeout=5000` + graceful WAL checkpoint shutdown. `[VERIFIED BY RUNNING]`
- **Strong leakage hygiene in Module 11/12**: `splits_v3` has 0 overlap across all 6 split pairs (including reserved multiclass set) and `eval_probs.py` strictly chooses thresholds on `val.csv` only. `[VERIFIED FROM REPORT]`
- **Unified `decide()` contract & fail-closed unloaded ML**: Live gateway and offline evaluator share `app.services.decision.decide()`, LLM is strictly gated on `decision == ALLOW`, and unloaded ML fails closed (`p_attack=0.60`). `[VERIFIED BY RUNNING]`
- **Gated continuous learning**: `_cl_lock`, atomic copy, frozen `BASELINE.json` floor, rollback support, and threadpool execution. `[CODE READ ONLY]`
- **Frontend compiles cleanly**: `npx tsc --noEmit` exits `0`. `[VERIFIED BY RUNNING]`

## Doc-vs-Code Mismatches Summary

See `PART6_claims.md` for full item-by-item tables covering `docs/PROJECT_PROGRESS.md`, `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md`, and `PART2.md` for `README.md`.

## Post-Inspection SHA-256 Verification (LAST)

```text
B9B446194A74642F98E2B1E5A74D7C3BEC0291034AA4F738FA9234539952BE35  1732  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\classification_report.json
4E8081616C0013AC441E2AC98960C2ED0B1ADC94962895DEDE060D7B8FEF46F8  1098695  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\classifier.joblib
FC971C41C92AB4598B0B3F670D5BEB61A04F6708DED9F804AD58144A4A7E6542  1450  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\confusion_matrix.json
21B786E9CF50722319309B4F0EA775F4C0DF9D6F99A846BAE7F7EE4C06D6F515  11169  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\feature_importance.json
FCAC2B388A61EFC95C19B3BC49995340AAB39AE1B230BF3EB09A7062F3493D01  1327  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\label_encoder.joblib
6EF7747376C7FCB1D66139B82F4CD6A56F59918878B5C42DAAE54F0C51A4F778  640  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\model_metadata.json
7089DD405BEB731FD521714BE857216E1807B098689B8DB445C51C798153F7A6  508315  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\vectorizer.joblib
03472B885409010B75F506CE6D0F7CEF9D535D12E88FAD12A07E2F54B3AAE90C  216863  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\v2\classifier.joblib
AF2698BCB6E5DB036F8CA8C96D0C1C7946C013C3FBE4FC479AC2FF0F62EDE4C3  1418  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\v2\metadata.json
C75D9E37CC70F1966B8226E082B205BACDD44C4B2F5890FA421EABBB88FFF828  978428  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\v2\vectorizer.joblib
349CD518D8A4384B1DA14BC0C3C2F04D0E3A5D8A7AA178F8A7BF2E376BC18DFD  216863  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_a\classifier.joblib
E112CF15F1F73C3C0362CE83D7241F06FF7828E226D29EDE2B5009E46F5794EA  1134  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_a\metadata.json
D3A303BB6ED340F06569E600D1E06BDD7750130947359D569D20D02293A99067  981048  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_a\vectorizer.joblib
AA444302B0C4B843A7F17B8634840DDF7AEACCD11C96E8598DB6C57023E1EC78  216863  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_b\classifier.joblib
E713F781B6EAA9268D2CDC7475F35B757835A7EFA5CBC9A49140F321DFF8462C  1158  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_b\metadata.json
D2CBE13B129BEC62F22AEF72CC2EB4538D7399DF06E60431F135D22B9E9E6720  980947  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_b\vectorizer.joblib
49B3F9782D3D643EB30EF67EECA07A69FE046C56DE34815899F6D00DE212D9A3  682182  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\multiclass_reserved_full.csv
ACDEC910E8720E55717BFAC6F7D05E189EEC7FBF4E3C8E0590B8D935D551B511  163695  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\multiclass_review_sheet.csv
8F674BA0101909B66C50393F7013640DBE3A56DEA2AADC82F095E27C11E8C68D  5213719  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\test.csv
8E46AB0B0C8727565D40A40DA05E8B643C7B352C172FEB9985C3B8F0254034E8  18123008  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\train_real.csv
5C6F47E24B1F1106D0812D459FD0554F0D92CEF45C439BC5064D5D03C383AC3C  18243588  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\train_real_plus_synth.csv
DDDAAEB0E4E8B7BE27268B2DF5AAFB5AF3C389EF05018861218A7B3CCCFCA67B  2500488  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\val.csv
459064BD83FBD9FAD6324AEE8174F5F4F8C860E75BE94462E87F45A5FE77B4EA  184320  C:\Users\Anjith S\Desktop\PI_fireWall\backend\firewall.db
```
