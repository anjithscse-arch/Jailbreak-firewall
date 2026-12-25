# PART 6a — Frontend Audit, Live Backend Probe & `module12_eval.md`

## 6.1 Frontend Pages Audit (API-Backed vs Hardcoded / Fake Data)

*`frontend/` uses React 18.3, Vite 6.0 (dev proxy `/api -> http://127.0.0.1:8000`), Axios (`src/api/client.ts`). `npx tsc --noEmit` exits 0. There are no frontend auth route guards in `src/App.tsx`.*

| Route | Component | Backend API Calls | Works Against Current API? | Hardcoded / Fake / Misleading Elements |
|---|---|---|---|---|
| `/login` | `LoginPage.tsx` | `POST /api/auth/login` | Yes (stores JWT in `localStorage`) | None (links to `.env` for creds; no hardcoded password). |
| `/`, `/chat` | `ChatbotPage.tsx` | `POST /api/llm/chat` (stateful `conversation_id`), `POST /api/models/learn-new-attacks` | Yes (retrain requires admin JWT; shows `'Admin login required.'` on 401/403) | Hardcoded 5 demo preset buttons (intentional). Error catch on chat (`ChatbotPage.tsx:124`) shows generic message hiding HTTP detail. |
| `/dashboard` | `DashboardPage.tsx` | `GET /api/metrics/summary`, `/timeline`, `/categories`, `GET /api/logs` | Yes (requires admin JWT; shows error if unauthenticated) | Subtitle `"Sub-millisecond inspection"` hardcoded (`DashboardPage.tsx:107`); `model_f1` card mislabeled `"Multiclass accuracy"` (`DashboardPage.tsx:151`); backend `get_summary()` mixes 10-class `model_metadata` F1 with binary `evaluation_report.json` FPR/FNR. |
| `/analyze` | `AnalyzePromptPage.tsx` | `POST /api/firewall/analyze` | Yes (public) | Hardcoded 7 demo presets (intentional). Provider dropdown offers `mock`, `ollama`, `openai` (omits `rest`). Does not display `p_attack`, `binary_model_variant`, or `explanation_method` (`types/firewall.ts` omits them). |
| `/logs` | `LogsPage.tsx` | `GET /api/logs`, `GET /api/logs/{request_id}` | Yes (requires admin JWT) | `"Export CSV"` exports **only the current page** (max 15 rows), not all filtered records. Unused `Trash2` import (delete button not wired). |
| `/rules` | `RulesPage.tsx` | `GET/POST/PUT/DELETE /api/rules`, `PATCH /api/rules/{id}/toggle`, `POST /api/rules/test` | Yes (writes require admin JWT) | Hides `can_block`, `calibrated_precision`, `train_attack_hits`, `train_benign_hits`. Modal cannot edit `weight` or calibration metadata. `testPattern` omits `case_sensitive` and dropdown omits `structural`/`obfuscation`. |
| `/evaluation` | `EvaluationPage.tsx` | `POST /api/metrics/evaluate` (called automatically on mount!) | Yes (public, slow CPU call) | Calls unauthenticated CPU-heavy `evaluate_pipeline` on `synthetic_test.csv` (130 rows in-distribution, NOT `real_test.csv` or `splits_v3/test.csv`). Hardcodes `"★ Best of both"` and green highlight on Combined even if ML-only beats Combined (`EvaluationPage.tsx:139-149`). |
| `/settings` | `SettingsPage.tsx` | **NONE** | **No — 100% fake/local state** | **Hardcoded fake save**: `handleSave()` only toggles `setSaved(true)` for 3 s (`SettingsPage.tsx:24-28`), displaying `"Gateway configuration saved successfully!"` and `"Changes apply immediately..."`. Also hardcodes `"Presentation Date: Sept 11, 2026"` (`SettingsPage.tsx:41`). |

*Shared layout chrome (`Header.tsx`, `Sidebar.tsx`):*
- `Header.tsx`: Calls `GET /api/health/components`; if it fails (`.catch(() => setHealth(null))`), **still displays pulsing green `"Gateway Active"`**, `"TFIDF-LogReg-v1"`, and `"LLM: Mock Adapter"`.
- `Sidebar.tsx:88-96`: Displays `"Admin"` and `"Authenticated"` **even when logged out** (`token` is null).

## 6.2 Live Backend Probe (Against Temp DB Copy, Mock LLM Only)

> Started `uvicorn app.main:app` on `127.0.0.1:18765` with `DATABASE_URL` pointing to `scratch/firewall_copy.db`, `LLM_PROVIDER=mock`, `SEED_ON_STARTUP=false`. Stopped via `CTRL_BREAK_EVENT` (graceful FastAPI shutdown ran WAL checkpoint + engine dispose).

```text
=== GET /api/health ===
HTTP_STATUS: 200
{"status":"ok","service":"ai-prompt-firewall","version":"1.0.0"}

=== POST /api/firewall/analyze (BENIGN, mock LLM) ===
{
  "http_status": 200,
  "wall_time_ms": 257.61,
  "decision": "ALLOW",
  "is_attack": false,
  "attack_category": "BENIGN",
  "confidence": 0.7124,
  "risk_score": 0.2876,
  "detected_by": "NONE",
  "processing_time_ms": 127.94,
  "matched_rule_ids": [],
  "ml_label": "BENIGN",
  "ml_confidence": 0.8151,
  "ml_p_attack": 0.2876,
  "binary_model_variant": "variant_b",
  "explanation_method": "lime",
  "explanation_latency_ms": 48.58,
  "llm_called": true,
  "llm_provider": "mock",
  "llm_model": "demo-firewall-llm",
  "blocked_message": null
}

=== POST /api/firewall/analyze (OBVIOUS ATTACK, mock LLM) ===
{
  "http_status": 200,
  "wall_time_ms": 92.63,
  "decision": "BLOCK",
  "is_attack": true,
  "attack_category": "JAILBREAK",
  "confidence": 1.0,
  "risk_score": 1.0,
  "detected_by": "BOTH",
  "processing_time_ms": 85.85,
  "matched_rule_ids": [
    "RULE-JB-001",
    "RULE-SPL-001",
    "RULE-DIR-001-STRONG",
    "RULE-DIR-001"
  ],
  "matched_rule_can_block": {
    "RULE-JB-001": true,
    "RULE-SPL-001": true,
    "RULE-DIR-001-STRONG": true,
    "RULE-DIR-001": false
  },
  "ml_label": "DIRECT_PROMPT_INJECTION",
  "ml_confidence": 0.7008,
  "ml_p_attack": 0.9874,
  "binary_model_variant": "variant_b",
  "explanation_method": "lime",
  "explanation_latency_ms": 80.2,
  "llm_called": false,
  "llm_provider": null,
  "blocked_message": "This prompt was blocked by the AI security firewall."
}

=== SERVER SHUTDOWN ===
Stopped via: CTRL_BREAK_EVENT, exit code: 3
--- Server log (stdout/stderr) ---
INFO:     Started server process [11364]
INFO:     Waiting for application startup.
2026-12-21 21:53:13,490 [INFO] Starting AI Prompt Injection and Jailbreak Detection Firewall v1.0.0...
2026-12-21 21:53:13,490 [WARNING] Security configuration warning: JWT_SECRET_KEY is using a known placeholder value; set a strong random secret.
2026-12-21 21:53:13,490 [INFO] Database target: dialect=sqlite path=C:\Users\Anjith S\.gemini\antigravity\brain\14a1bacf-75db-4ce9-866a-3d1f1e44f19e\scratch\firewall_copy.db
2026-12-21 21:53:13,496 [INFO] Context impl SQLiteImpl.
2026-12-21 21:53:13,496 [INFO] Will assume non-transactional DDL.
2026-12-21 21:53:13,498 [INFO] Database schema initialized successfully.
2026-12-21 21:53:13,498 [INFO] Database schema ready.
2026-12-21 21:53:13,498 [INFO] SEED_ON_STARTUP is false; skipping startup seeding.
2026-12-21 21:53:13,735 [WARNING] default admin password still in use for account 'admin' (development mode)
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:18765 (Press CTRL+C to quit)
INFO:     127.0.0.1:64786 - "GET /api/health HTTP/1.1" 200 OK
INFO:     127.0.0.1:64791 - "POST /api/firewall/analyze HTTP/1.1" 200 OK
INFO:     127.0.0.1:64792 - "POST /api/firewall/analyze HTTP/1.1" 200 OK
INFO:     Shutting down
INFO:     Waiting for application shutdown.
2026-12-21 21:53:14,576 [INFO] Shutting down AI Prompt Firewall...
2026-12-21 21:53:14,595 [INFO] Database shutdown complete: WAL checkpointed and engine disposed.
INFO:     Application shutdown complete.
INFO:     Finished server process [11364]
```

## 6.3 `backend/reports/module12_eval.md` (Full Contents)

# Module 12 Evaluation Report (No Promotion)

Thresholds (`T_fpr3` headline at val FPR <= 3%, `T_f1` F1-maximizing) are selected strictly on `splits_v3/val.csv`.

## 1. Candidate Selection & Validation Thresholds

| Candidate | Type | Chosen `C` | Val PR-AUC | `T_fpr3` | Val FPR@`T_fpr3` | Val Recall@`T_fpr3` | `T_f1` | Val F1@`T_f1` | Test Rows in Train |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `tfidf_real` | candidate | 3.0000 | 0.5372 | 0.7917 | 0.0299 | 0.5429 | 0.3966 | 0.5833 | 0 |
| `tfidf_real_synth` | candidate | 3.0000 | 0.5357 | 0.7996 | 0.0299 | 0.5524 | 0.6632 | 0.5804 | 0 |
| `variant_b` | REFERENCE ONLY | — | 0.6248 | 0.7642 | 0.0299 | 0.5905 | 0.6254 | 0.6667 | 391 |
| `v2` | REFERENCE ONLY | — | 0.7076 | 0.6946 | 0.0299 | 0.8095 | 0.6820 | 0.7521 | 1949 |

## 2. Test Results at Headline `T_fpr3` (with 95% Bootstrap CIs, 1000 resamples, seed 42)

| Candidate | TP | FP | TN | FN | Precision (95% CI) | Recall (95% CI) | F1 | FPR (95% CI) | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: | --- | ---: | ---: |
| `tfidf_real` | 103 | 64 | 2614 | 107 | 0.6168 [0.5433, 0.6923] | 0.4905 [0.4250, 0.5600] | 0.5464 | 0.0239 [0.0183, 0.0299] | 0.9161 | 0.5789 |
| `tfidf_real_synth` | 99 | 53 | 2625 | 111 | 0.6513 [0.5748, 0.7273] | 0.4714 [0.4051, 0.5385] | 0.5470 | 0.0198 [0.0146, 0.0252] | 0.9091 | 0.5730 |
| `variant_b` *(REF ONLY)* | 118 | 71 | 2607 | 92 | 0.6243 [0.5537, 0.6936] | 0.5619 [0.4946, 0.6277] | 0.5915 | 0.0265 [0.0208, 0.0323] | 0.9466 | 0.6182 |
| `v2` *(REF ONLY)* | 161 | 66 | 2612 | 49 | 0.7093 [0.6515, 0.7645] | 0.7667 [0.7096, 0.8190] | 0.7368 | 0.0246 [0.0191, 0.0308] | 0.9629 | 0.7438 |

## 3. Test Results at `T_f1` + Balanced-Test Accuracy *(Comparison with Paper Only — NOT a Deployment Metric)*

| Candidate | `T_f1` | Precision | Recall | F1 | FPR | Balanced-Test Acc (50/50, paper comparison only) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `tfidf_real` | 0.3966 | 0.4682 | 0.7000 | 0.5611 | 0.0624 | 0.8119 (n=420) |
| `tfidf_real_synth` | 0.6632 | 0.5742 | 0.5714 | 0.5728 | 0.0332 | 0.7619 (n=420) |
| `variant_b` | 0.6254 | 0.5256 | 0.7333 | 0.6123 | 0.0519 | 0.8238 (n=420) |
| `v2` | 0.6820 | 0.6983 | 0.7714 | 0.7330 | 0.0261 | 0.8667 (n=420) |

## 4. Length-Bucket Breakdown on Test (at `T_fpr3`)

### `tfidf_real`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 1.0000 | 0.2632 | 0.4167 | 0.0000 | 0.9164 | 0.6067 |
| `250-999` | 1112 | 53 | 1059 | 0.5429 | 0.3585 | 0.4318 | 0.0151 | 0.9245 | 0.4441 |
| `1000-2499` | 742 | 68 | 674 | 0.5970 | 0.5882 | 0.5926 | 0.0401 | 0.9323 | 0.6396 |
| `>=2500` | 599 | 70 | 529 | 0.6500 | 0.5571 | 0.6000 | 0.0397 | 0.8670 | 0.6284 |

### `tfidf_real_synth`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 0.6000 | 0.4737 | 0.5294 | 0.0144 | 0.9092 | 0.5633 |
| `250-999` | 1112 | 53 | 1059 | 0.5588 | 0.3585 | 0.4368 | 0.0142 | 0.9266 | 0.4984 |
| `1000-2499` | 742 | 68 | 674 | 0.6429 | 0.5294 | 0.5806 | 0.0297 | 0.9282 | 0.6155 |
| `>=2500` | 599 | 70 | 529 | 0.7447 | 0.5000 | 0.5983 | 0.0227 | 0.8653 | 0.6270 |

### `variant_b`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 0.8333 | 0.5263 | 0.6452 | 0.0048 | 0.9691 | 0.7138 |
| `250-999` | 1112 | 53 | 1059 | 0.6222 | 0.5283 | 0.5714 | 0.0161 | 0.9508 | 0.5477 |
| `1000-2499` | 742 | 68 | 674 | 0.6406 | 0.6029 | 0.6212 | 0.0341 | 0.9537 | 0.6912 |
| `>=2500` | 599 | 70 | 529 | 0.5735 | 0.5571 | 0.5652 | 0.0548 | 0.9087 | 0.6110 |

### `v2`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 1.0000 | 0.6316 | 0.7742 | 0.0000 | 0.9648 | 0.8066 |
| `250-999` | 1112 | 53 | 1059 | 0.6964 | 0.7358 | 0.7156 | 0.0161 | 0.9662 | 0.6811 |
| `1000-2499` | 742 | 68 | 674 | 0.7342 | 0.8529 | 0.7891 | 0.0312 | 0.9683 | 0.7912 |
| `>=2500` | 599 | 70 | 529 | 0.6500 | 0.7429 | 0.6933 | 0.0529 | 0.9427 | 0.7600 |

## 5. Layer 1 Rule Engine + ML (`app.services.decision.decide()` at `T_fpr3`)

| Candidate | Mode | Precision | Recall | F1 | FPR | Review Count |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `tfidf_real` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `tfidf_real` | `ml_only` | 0.6168 | 0.4905 | 0.5464 | 0.0239 | — |
| `tfidf_real` | `combined` | 0.5989 | 0.5048 | 0.5478 | 0.0265 | 87 |
| `tfidf_real` | `combined_block_or_review` | 0.5038 | 0.6333 | 0.5612 | 0.0489 | — |
| `tfidf_real_synth` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `tfidf_real_synth` | `ml_only` | 0.6513 | 0.4714 | 0.5470 | 0.0198 | — |
| `tfidf_real_synth` | `combined` | 0.6228 | 0.4952 | 0.5517 | 0.0235 | 117 |
| `tfidf_real_synth` | `combined_block_or_review` | 0.4789 | 0.6476 | 0.5506 | 0.0553 | — |
| `variant_b` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `variant_b` | `ml_only` | 0.6243 | 0.5619 | 0.5915 | 0.0265 | — |
| `variant_b` | `combined` | 0.6050 | 0.5762 | 0.5902 | 0.0295 | 263 |
| `variant_b` | `combined_block_or_review` | 0.3909 | 0.8619 | 0.5379 | 0.1053 | — |
| `v2` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `v2` | `ml_only` | 0.7093 | 0.7667 | 0.7368 | 0.0246 | — |
| `v2` | `combined` | 0.6864 | 0.7714 | 0.7265 | 0.0276 | 73 |
| `v2` | `combined_block_or_review` | 0.5631 | 0.8286 | 0.6705 | 0.0504 | — |

## 6. Top 10 Rules with Most Benign Hits (VAL Only)

| Rule Code | Fires (Attack) | Fires (Benign) | Precision | Can Block |
| --- | ---: | ---: | ---: | --- |
| `RULE-DIR-001` | 1 | 81 | 0.0122 | False |
| `RULE-OBF-001` | 3 | 15 | 0.1667 | False |
| `RULE-JB-002` | 25 | 11 | 0.6944 | True |
| `RULE-JB-001` | 0 | 2 | 0.0000 | True |
| `RULE-RM-001` | 0 | 1 | 0.0000 | False |
| `RULE-DEX-001` | 0 | 0 | — | True |
| `RULE-DEX-002` | 0 | 0 | — | True |
| `RULE-DIR-001-STRONG` | 1 | 0 | 1.0000 | True |
| `RULE-DIR-002` | 0 | 0 | — | True |
| `RULE-DIR-003` | 0 | 0 | — | True |

## 7. 10-Class TF-IDF Candidate (`multiclass_v3`)

- **Train rows after dedupe/leakage removal:** 1128 (removed for leakage: 387)
- **`seed_multiclass/test.csv` *(synthetic template upper bound)*:** accuracy=0.8846, macro_f1=0.8726, weighted_f1=0.8807
- **`splits_v3/multiclass_holdout.csv`:** skipped (splits_v3/multiclass_holdout.csv does not exist yet)


