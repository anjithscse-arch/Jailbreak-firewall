# Batch 3 Report — Frontend & Backend Fixes (`F-08`, `F-13`, `F-18`, `F-19`, `F-09`, `F-12`)

- **Branch / Commit:** `fix/batch-3-frontend-backend` merged `--ff-only` into `integration` at **`8e14f21`** (base `c73c012`).
- **Push status:** Local only (`integration` is ahead 8 of `origin/integration` @ `5017ce9`). **Not pushed.**
- **Scope:** 20 files changed (`+1097 / -480`). Zero rule, model, threshold, dataset, or DB schema changes. Zero major dependency upgrades and zero repo package installs.
- **Protected file hashes:** `HASH_CHECKED=84`, `HASH_MISMATCHES=0` against baseline `part_a_sha_before.txt`.

---

## Summary by Audit Finding

| Finding | Status | What Changed | Evidence |
| --- | --- | --- | --- |
| **F-08** (390px mobile layout, no horizontal page scroll) | Fixed | Responsive slide-over mobile drawer in `Sidebar.tsx`, hamburger menu button & truncation in `Header.tsx`, `overflow-x-hidden` and `p-4 md:p-8` in `Layout.tsx`, wrapping headers/controls and `overflow-x-auto` table wrappers (`min-w-[440px]` on `EvaluationPage.tsx`). | 14/14 mobile (`390×844`) overflow checks (`7` logged out + `7` admin) reported exact `scrollWidth=390`, `innerWidth=390`; mobile drawer open/close verified. |
| **F-09** (Unbounded rate-limiter key map) | Fixed | `backend/app/core/rate_limit.py`: switched `_hits` to `OrderedDict` with `move_to_end(key)` on hit, stale-key purge on capacity, and `popitem(last=False)` LRU eviction loop enforcing `_MAX_TRACKED_KEYS = 4096` even under active unique-IP floods. | `test_f09_rate_limiter_lru_eviction_small_cap` and `test_f09_rate_limiter_default_cap_bounded_under_active_flood` passed. |
| **F-12** (Rule regex patterns exposed publicly) | Fixed | `backend/app/schemas/rules.py` (`pattern: Optional[str] = None`), `backend/app/api/rules.py` (`_serialize_rule` checks `is_active_admin(current_user)` on `GET /api/rules` and `GET /api/rules/{id}`), `frontend/src/types/rules.ts`, `RulesPage.tsx` (`Hidden (admin only)` lock pill when `pattern === null`). | `test_f12_rule_patterns_visible_only_to_active_admins` (anonymous, `viewer`, `analyst` get `None`; active `admin` gets real regex). Verified in `lo_rules.png`, `viewer_rules.png`, and `admin_rules.png`. |
| **F-13** (Rule search did not filter) | Fixed | `frontend/src/pages/RulesPage.tsx`: debounced `search` (`200ms`) passed to `rulesApi.getRules({ search })` plus `<form>` submit with `Search` button. | `test_f13_rule_search_filters_by_code_or_name` passed; live browser QA filtered `28` → `1` (`RULE-DEX-003`) → `0` (`ZZZZ_NO_MATCH_999`). |
| **F-18** (Fake/hardcoded auth, health, settings & dashboard labels) | Fixed | Added `frontend/src/context/AuthContext.tsx` verifying stored JWT via `GET /api/auth/me` (clears bad/expired tokens). `Sidebar.tsx` shows real user/role or `Guest / Not signed in` + `Sign In` link. `Header.tsx` shows live `Gateway Active` / `Gateway Degraded` / `Gateway Offline`, model + `(binary_backend)`, and `LLM:` provider. `backend/app/api/health.py` adds non-secret `display_settings` under `components` (no secret keys). `SettingsPage.tsx` fetches live `display_settings`. `DashboardPage.tsx` fixes `"Sub-millisecond inspection"` → `"Average inspection time"` and `"Multiclass accuracy"` → `"Active model F1 score"`. | `test_f18_health_components_exposes_non_secret_display_settings` passed; live checks confirmed `Guest` + `Sign In`, `Gateway Active`, `(tfidf)`, `LLM: mock`, live `0.70`/`0.60`/`mock`/rate limits, and corrected dashboard labels. |
| **F-19** (Auth-aware controls, errors, REVIEW badge, on-demand eval, CSV export) | Fixed | Added `frontend/src/api/errors.ts` (`extractApiErrorMessage`). Hid admin-only controls when `!isAdmin` (`Learn from Logged Attacks`, `Provider (admin override):`, `Add Detection Rule`, `Edit`/`Delete`/toggle/`Actions`, Pattern Testing Sandbox); added clean `"Admin login required..."` cards with `Sign In` links on Dashboard, Logs, and Evaluation (no unnecessary 401/403 calls when logged out or viewer). `ChatbotPage.tsx` shows amber `REVIEW` badge instead of `BLOCKED` and labels `TF-IDF Feature Weights (Fallback)`. `AnalyzePromptPage.tsx` adds `rest` (`Generic REST`) for admins, shows isolation banner for `REVIEW` too, and fixes benign token sign (`-`). `EvaluationPage.tsx` runs `POST /api/metrics/evaluate` only on clicking `Run Live Benchmark`, and only prints `"Highest F1 on this split."` when combined F1 is actually highest. `LogsPage.tsx` adds `User` column, `.toFixed(2) ms` latency, multi-page CSV export (`page_size=100` with active filters), and CSV formula-injection neutralization (`'`, prefixing leading `=`, `+`, `-`, `@`, `\t`, `\r`). | All verified in headless browser QA: `0` auto-POSTs to `/api/metrics/evaluate`, `200 OK` on click, `42` CSV rows exported across multiple pages with `User` header and both `=SUM(A1:A2)` and `+cmd_check` prefixed with `'`. |

---

## Automated Checks

- **Backend `pytest -q`:** `221 passed in 125.70s` (`216` existing + `5` new tests in `backend/app/tests/test_batch_3_frontend_backend.py`).
- **Frontend `tsc && vite build`:** exited `0` (`dist/index.html 1.10 kB`, `dist/assets/index-C0k8j8mg.css 29.82 kB`, `dist/assets/index-gMsx5VbE.js 754.42 kB`, built in `22.50s`). Standard Vite chunk-size warning (`> 500 kB`) remains non-fatal.
- **Note on `client.ts`:** Axios default timeout is `30000 ms`; `POST /api/metrics/evaluate` returned `200 OK` within that timeout during the live browser run on this machine.

---

## Headless Chromium Browser QA (`1280×800` & `390×844`)

Run against a read-only `sqlite3.backup()` copy of `backend/firewall.db` with `LLM_PROVIDER=mock`, temporary users `b3_qa_admin` (`admin`) and `b3_qa_viewer` (`viewer`) created only in the temp DB, and 18 synthetic log rows (including `=SUM(A1:A2)` and `+cmd_check`) inserted only in the temp DB.

- **Page errors:** `0`
- **Console errors:** `0`
- **Unexpected auto-POSTs to `/api/metrics/evaluate`:** `0`
- **Viewport overflow checks:** `21 / 21` passed (`scrollWidth === innerWidth`):
  - Logged out desktop (`1280×800`): `/chat`, `/dashboard`, `/analyze`, `/logs`, `/rules`, `/evaluation`, `/settings` — all `1280 / 1280`
  - Logged out mobile (`390×844`): all 7 routes — all `390 / 390`
  - Admin mobile (`390×844`): all 7 routes — all `390 / 390`
- **Functional assertions:**
  - `lo_sidebar_guest_signin`: `true`
  - `lo_header_active_live`: `true` (`Gateway Active`, `(tfidf)`, `LLM: mock`)
  - `lo_chat_hides_learn`: `true`
  - `lo_dashboard_requires_admin` / `lo_logs_requires_admin` / `lo_evaluation_requires_admin`: all `true`
  - `lo_analyze_hides_provider`: `true`
  - `lo_rules_hides_patterns` / `lo_rules_hides_admin_controls`: both `true`
  - `f13_rule_search`: `true` (`28` → `1` matching `RULE-DEX-003` → `0` matching `ZZZZ_NO_MATCH_999`)
  - `lo_settings_live_display`: `true` (`0.70`, `0.60`, rate limits, read-only notice, no Save button)
  - `mobile_drawer_toggle`: `true` (opens showing `/login` link, closes cleanly)
  - `viewer_role_shown` / `viewer_rules_hides_patterns_and_admin` / `viewer_dashboard_requires_admin` / `viewer_analyze_hides_provider` / `viewer_chat_hides_learn` / `viewer_chat_privacy_block`: all `true`
  - `admin_dashboard_labels`: `true`
  - `admin_analyze_shows_provider_and_rest`: `true`
  - `admin_rules_tester_works`: `true` (`TRIGGERED / MATCH`)
  - `admin_rules_crud`: `created: true`, `deleted: true`
  - `admin_rules_shows_patterns`: automated string check reported `false` **solely because of case sensitivity** (`inner_text()` returns CSS-transformed `"AD-HOC PATTERN TESTING SANDBOX"` while the assertion checked mixed-case `"Ad-Hoc Pattern Testing Sandbox"`). Visually confirmed in `admin_rules.png` that real regex patterns, `Add Detection Rule`, and the Pattern Testing Sandbox are all rendered for admin.
  - `admin_eval_idle_no_autopost`: `true`
  - `admin_eval_button_runs`: `true` (`POST /api/metrics/evaluate` returned `200 OK`, matrix & confusion matrix rendered)
  - `admin_logs_user_and_csv`: `true` (`has_user_col`, `csv_header_has_user`, `csv_row_count=42`, `multi_page_exported`, `sum_formula_neutralized`, `plus_formula_neutralized`)
  - `admin_chat_shows_learn` / `admin_chat_allow_and_block`: both `true`

### Cleanup & Integrity
- Temporary Playwright venv (`D:\pi_fw_b3_pw_venv`) and Chromium directory (`D:\pi_fw_b3_pw_browsers`) deleted (`VENV_EXISTS=False`, `BROWSERS_EXISTS=False`).
- Local ports `8000` and `5173` confirmed clear (`PORTS_LISTENING=0`).
- Protected SHA-256 baseline check: `HASH_CHECKED=84`, `HASH_MISMATCHES=0`.

---

## Screenshots (`handoff_report/batch3_shots/`, untracked)

- `lo_rules.png` — Desktop logged-out Rules (`Guest / Sign In`, live header, `Hidden (admin only)`)
- `viewer_rules.png` — Desktop `viewer` Rules (role shown, patterns & admin controls hidden)
- `admin_rules.png` — Desktop `admin` Rules (real regex patterns, tester, `Add Detection Rule`, `Edit`/`Delete`)
- `admin_dashboard.png` — Desktop `admin` Dashboard (corrected KPI labels, rounded latency, charts)
- `admin_evaluation_idle.png` — Desktop `admin` Evaluation idle state (no auto-POST)
- `admin_evaluation_result.png` — Desktop `admin` Evaluation after clicking `Run Live Benchmark`
- `admin_logs.png` — Desktop `admin` Logs (`User` column, rounded latency, `REVIEW`/`BLOCK`/`ALLOW`, `Export CSV`)
- `admin_settings.png` — Desktop `admin` Settings (live `0.70`/`0.60`/`mock`, read-only notice)
- `mobile_chat.png`, `mobile_rules.png`, `mobile_drawer.png` — Mobile `390×844` logged-out views and slide-over drawer
- `admin_mobile_dashboard.png`, `admin_mobile_logs.png`, `admin_mobile_evaluation.png`, `admin_mobile_settings.png` — Mobile `390×844` admin views
- `qa_results.json` — Raw Playwright QA JSON output

---

## Not Verified / Known Limitations

1. **Physical mobile devices / Safari iOS:** Responsive checks ran in headless Chromium at `390×844`; real phone touch/keyboard/safe-area quirks were not tested.
2. **Degraded / offline Header states:** Only `Gateway Active` (`ok`) was observed live; `Gateway Degraded` and `Gateway Offline` header badges were read in code, not simulated via fault injection.
3. **Rule modal layout at 390px:** Create/Edit rule modal inside `RulesPage.tsx` uses `grid-cols-3` for Category / Pattern Type / Severity and was not opened at `390px` width in the script.
4. **CSV export in Excel/LibreOffice:** Neutralization (`'` prefix) was verified in raw CSV text; actual spreadsheet application rendering was not tested.
5. **Non-mock LLM providers:** Tested only with `LLM_PROVIDER=mock`; Ollama, OpenAI, and Generic REST were not exercised.
6. **Chatbot `REVIEW` fallback text & LIME button label:** `ChatbotPage.tsx` renders an amber `REVIEW` badge correctly, though its fallback string when `blocked_message` is absent still reads `"blocked"`, and the expand button says `View LIME Explanation` even when the panel shows `TF-IDF Feature Weights (Fallback)`.
7. **Deferred major upgrade:** `react-router-dom` v7 major upgrade from Batch 1 audit remains deferred per the no-major-upgrade constraint.
8. **Out-of-scope earlier items:** `b2_atk_09`, `b2_sp_09`, and `b2_sp_20` from Batch 2 remain untouched as instructed; `integration` remains unpushed.
