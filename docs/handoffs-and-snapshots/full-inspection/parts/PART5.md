# PART 5 — API Inventory, Security Controls & Database Inspection

## 5.1 Complete Endpoint Inventory (31 Endpoints)

*Paths and schema limits were introspected from `app.openapi()` (FastAPI `0.166.0` wraps `api_router` as `_IncludedRouter`). Login requirement and role were verified directly from each router source file.*

| Method | Path | Login Required | Role | Input Size / Field Limits | Source |
|---|---|---|---|---|---|
| `POST` | `/api/auth/login` | No | Public | `username`: 3–64 chars; `password`: 4–128 chars | `api/auth.py:16` |
| `GET` | `/api/auth/me` | Yes | Any active user (`get_current_user`) | None | `api/auth.py:47` |
| `GET` | `/api/health` | No | Public | None | `api/health.py:16` |
| `GET` | `/api/health/components` | No | Public | None | `api/health.py:26` |
| `POST` | `/api/firewall/analyze` | No | Public | `prompt`: 1–10,000 chars; `conversation_id`: <=64; `user_id`: <=64 | `api/firewall.py:19` |
| `POST` | `/api/firewall/analyze-batch` | No | Public | `prompts`: list 1–50 items (each prompt checked via `AnalyzePromptRequest` <=10,000 chars) | `api/firewall.py:25` |
| `POST` | `/api/llm/chat` | No | Public | `messages`: min 1 item, **no `maxItems`**; `ChatMessage.content` **no `maxLength`** on schema (user turns checked later in `AnalyzePromptRequest` <=10,000); `conversation_id`: <=64, `^[A-Za-z0-9_-]+$` | `api/llm.py:14` |
| `GET` | `/api/rules` | No | Public | Optional filters (`category`, `severity`, `enabled`, `search`: unbounded) | `api/rules.py:25` |
| `POST` | `/api/rules` | Yes | `admin` | `rule_code`: 3–64; `name`: 3–128; `description`: >=5; `pattern`: >=1 (**unbounded max**); `weight`: 0.1–5.0; `calibrated_precision`: 0.0–1.0; `train_*_hits`: >=0 | `api/rules.py:50` |
| `GET` | `/api/rules/{rule_id}` | No | Public | `rule_id`: int | `api/rules.py:87` |
| `PUT` | `/api/rules/{rule_id}` | Yes | `admin` | `pattern`: **unbounded**; `calibrated_precision`: 0.0–1.0; `train_*_hits`: >=0; other optional strings unbounded | `api/rules.py:96` |
| `DELETE` | `/api/rules/{rule_id}` | Yes | `admin` | `rule_id`: int | `api/rules.py:119` |
| `PATCH` | `/api/rules/{rule_id}/toggle` | Yes | `admin` | `rule_id`: int | `api/rules.py:137` |
| `POST` | `/api/rules/test` | No | Public | `prompt`: >=1 (**no maxLength**); `pattern`: **unbounded** (ReDoS + cache-growth risk) | `api/rules.py:157` |
| `GET` | `/api/logs` | Yes | `admin` | `page`: >=1; `page_size`: 1–100; optional filters | `api/logs.py:27` |
| `GET` | `/api/logs/statistics` | Yes | `admin` | None | `api/logs.py:67` |
| `GET` | `/api/logs/{request_id}` | Yes | `admin` | `request_id`: str | `api/logs.py:77` |
| `DELETE` | `/api/logs/{request_id}` | Yes | `admin` | `request_id`: str | `api/logs.py:118` |
| `GET` | `/api/metrics/summary` | Yes | `admin` | None | `api/metrics.py:23` |
| `GET` | `/api/metrics/timeline` | Yes | `admin` | None | `api/metrics.py:33` |
| `GET` | `/api/metrics/categories` | Yes | `admin` | None | `api/metrics.py:43` |
| `POST` | `/api/metrics/evaluate` | No | Public | Body optional (`EvaluateRequest` fields ignored); runs CPU-heavy LIME benchmark synchronously on event loop | `api/metrics.py:53` |
| `GET` | `/api/datasets` | No | Public | None | `api/datasets.py:19` |
| `POST` | `/api/datasets/upload` | Yes | `admin` | `file`: `UploadFile` (**NO file size limit**; unsanitized `file.filename` path join) | `api/datasets.py:37` |
| `POST` | `/api/datasets/validate` | No | Public | `file`: `UploadFile` (**NO file size limit**; unsanitized `file.filename` path join) | `api/datasets.py:78` |
| `DELETE` | `/api/datasets/{dataset_id}` | Yes | `admin` | `dataset_id`: int | `api/datasets.py:99` |
| `GET` | `/api/models` | No | Public | None | `api/models.py:24` |
| `GET` | `/api/models/active` | No | Public | None | `api/models.py:31` |
| `POST` | `/api/models/retrain` | Yes | `admin` | None (sync `train_model()` on event loop) | `api/models.py:38` |
| `POST` | `/api/models/learn-new-attacks` | Yes | `admin` | None (runs in threadpool with `_cl_lock`) | `api/models.py:88` |
| `POST` | `/api/models/rollback/{version}` | Yes | `admin` | `version`: str (unsanitized path join `versions_dir / version`) | `api/models.py:109` |

*Totals: 31 endpoints — 14 authenticated (13 `admin`, 1 any active user), 17 public. Note: `analyst` and `viewer` roles exist in `users` CHECK constraint and `UserRole` enum, but no endpoint distinguishes them from `admin`.*

## 5.2 CORS, Rate Limiting, Error Handling & ML Failure Behavior

### CORS Settings (`backend/app/main.py:80-86`, `backend/app/config.py:62`)
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```
Runtime `CORS_ORIGINS` (from `extra_checks.txt`): `['http://localhost:5173', 'http://localhost:3000', 'http://127.0.0.1:5173', 'http://localhost:80']` with `allow_credentials=True`, `allow_methods=['*']`, `allow_headers=['*']`.

### Rate Limiting
**None.** Verified by searching all `backend/app/**/*.py` files for `slowapi`, `rate_limit`, `ratelimit`, and `limiter` — 0 matches.

### Global Error Handling (`backend/app/main.py:93-134`)
```python
@app.exception_handler(FirewallException)
async def firewall_exception_handler(request: Request, exc: FirewallException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Input validation failed",
                "details": exc.errors(),
            },
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled system error: {exc}", exc_info=True)
    message = str(exc) if settings.DEBUG else "An unexpected internal server error occurred."
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": message,
            },
        },
    )
```
Note: In development (`DEBUG=true`), `unhandled_exception_handler` returns raw `str(exc)`. In production, `startup_checks.py` emits a warning (not an error) if `DEBUG=true`.

### What happens if a model file fails to load or the ML step raises?
**Case A — Binary model (`artifacts_binary/<variant>/`) missing or fails to load (`backend/app/ml/predict.py:51-76`):**
Falls back to the 10-class model's non-`BENIGN` probability sum (`p_attack`):
```python
        if not (vec_path.exists() and clf_path.exists()):
            logger.warning(f"Binary model artifacts not found at {variant_dir}; using multiclass p_attack fallback.")
            self.binary_vectorizer = None
            self.binary_classifier = None
            self.binary_metadata = {}
            self._active_binary_variant = target_variant
            return
...
        except Exception as e:
            logger.error(f"Error loading binary model artifacts from {variant_dir}: {e}")
            self.binary_vectorizer = None
            self.binary_classifier = None
            self.binary_metadata = {}
            self._active_binary_variant = target_variant
```
*(Silent degrade to multiclass `p_attack`; still inspects prompts, does not automatically block.)*

**Case B — Multiclass model (`artifacts/`) missing or fails to load (`backend/app/ml/predict.py:85-110, 125-138`):**
First tries to auto-train via `train_model()` if files are missing; if auto-train or `joblib.load()` fails (`self._is_loaded` remains `False` or `self.classifier is None`), `predict()` returns a **fail-closed fallback** (`p_attack=0.60`):
```python
        if not self._is_loaded or self.classifier is None:
            # Fail-closed fallback if model could not be loaded (routes prompt to REVIEW)
            return {
                "label": AttackCategory.JAILBREAK.value,
                "confidence": 0.50,
                "probabilities": {AttackCategory.BENIGN.value: 0.50},
                "p_attack": 0.60,
                "binary_model_variant": None,
                "top_features": [],
                "explanation_method": None,
                "explanation_latency_ms": 0.0,
                "model_version": "fallback-unloaded",
                "latency_ms": 0.0,
            }
```
Because default `REVIEW_THRESHOLD=0.50` and `DEFAULT_ML_THRESHOLD=0.70`, `decide()` routes `p_attack=0.60` to **`REVIEW`** (`SECURE_MODE=False`) or **`BLOCK`** (`SECURE_MODE=True`), and `firewall_service.py:160` (`if decision == FirewallDecision.ALLOW.value and request.forward_to_llm:`) ensures the **LLM is NOT called**. *(Caveat: if an admin raises `REVIEW_THRESHOLD > 0.60` and `DEFAULT_ML_THRESHOLD > 0.60`, this hardcoded `0.60` would allow.)*

**Case C — Model is loaded, and `predict()` raises an exception at inference time (`backend/app/ml/predict.py:140-173`):**
There is **NO `try/except`** around `self.vectorizer.transform`, `self.classifier.predict_proba`, `self.binary_vectorizer.transform`, or `self.binary_classifier.predict_proba`. An exception propagates out of `firewall_service.analyze_prompt()` (before Step 6 LLM dispatch) to `unhandled_exception_handler`, returning **HTTP 500** (so it **blocks/errors out**, never forwards to the LLM, and skips audit DB logging).

**Case D — LIME explainer raises (`backend/app/ml/explain.py:92-95`):**
Caught, logs a warning, and falls back to `_fallback_tfidf_explain` (returns `explanation_method="tfidf_fallback"`). Decision verdict is unaffected.

**Case E — Rule Engine DB query fails (`backend/app/services/rule_engine_service.py:67-70`):**
Logs a warning and falls back to in-memory `DEFAULT_RULES` (so Layer 1 stays active rather than failing open).

## 5.3 Database Schema, Row Counts, Rules & Metadata (From Temp Copy Only)

> Source: SQLite backup API copy (`mode=ro`) of `backend/firewall.db`. No prompt text or password hashes printed.

```text
=== DATABASE TABLES & ROW COUNTS (from copy) ===
  alembic_version           1 rows
  dataset_records           2 rows
  detection_events          21 rows
  detection_rules           27 rows
  model_metadata            4 rows
  prompt_records            23 rows
  users                     1 rows

=== DATABASE SCHEMA DDL (tables, indexes, triggers from copy) ===
-- index: ix_dataset_records_id (on dataset_records)
CREATE INDEX ix_dataset_records_id ON dataset_records (id);

-- index: ix_detection_events_id (on detection_events)
CREATE INDEX ix_detection_events_id ON detection_events (id);

-- index: ix_detection_events_request_id (on detection_events)
CREATE INDEX ix_detection_events_request_id ON detection_events (request_id);

-- index: ix_detection_rules_category (on detection_rules)
CREATE INDEX ix_detection_rules_category ON detection_rules (category);

-- index: ix_detection_rules_enabled (on detection_rules)
CREATE INDEX ix_detection_rules_enabled ON detection_rules (enabled);

-- index: ix_detection_rules_id (on detection_rules)
CREATE INDEX ix_detection_rules_id ON detection_rules (id);

-- index: ix_detection_rules_rule_code (on detection_rules)
CREATE UNIQUE INDEX ix_detection_rules_rule_code ON detection_rules (rule_code);

-- index: ix_model_metadata_id (on model_metadata)
CREATE INDEX ix_model_metadata_id ON model_metadata (id);

-- index: uq_model_metadata_single_active (on model_metadata)
CREATE UNIQUE INDEX uq_model_metadata_single_active ON model_metadata (active) WHERE active = 1;

-- index: ix_prompt_records_attack_category (on prompt_records)
CREATE INDEX ix_prompt_records_attack_category ON prompt_records (attack_category);

-- index: ix_prompt_records_conversation_id (on prompt_records)
CREATE INDEX ix_prompt_records_conversation_id ON prompt_records (conversation_id);

-- index: ix_prompt_records_created_at (on prompt_records)
CREATE INDEX ix_prompt_records_created_at ON prompt_records (created_at);

-- index: ix_prompt_records_decision (on prompt_records)
CREATE INDEX ix_prompt_records_decision ON prompt_records (decision);

-- index: ix_prompt_records_detected_by (on prompt_records)
CREATE INDEX ix_prompt_records_detected_by ON prompt_records (detected_by);

-- index: ix_prompt_records_id (on prompt_records)
CREATE INDEX ix_prompt_records_id ON prompt_records (id);

-- index: ix_prompt_records_original_prompt_hash (on prompt_records)
CREATE INDEX ix_prompt_records_original_prompt_hash ON prompt_records (original_prompt_hash);

-- index: ix_prompt_records_request_id (on prompt_records)
CREATE UNIQUE INDEX ix_prompt_records_request_id ON prompt_records (request_id);

-- index: ix_prompt_records_user_id (on prompt_records)
CREATE INDEX ix_prompt_records_user_id ON prompt_records (user_id);

-- index: ix_users_id (on users)
CREATE INDEX ix_users_id ON users (id);

-- index: ix_users_username (on users)
CREATE UNIQUE INDEX ix_users_username ON users (username);

-- table: alembic_version (on alembic_version)
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- table: dataset_records (on dataset_records)
CREATE TABLE dataset_records (
	id INTEGER NOT NULL, 
	name VARCHAR(128) NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	row_count INTEGER NOT NULL, 
	class_distribution TEXT NOT NULL, 
	validation_status VARCHAR(32) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

-- table: detection_events (on detection_events)
CREATE TABLE "detection_events" (
	id INTEGER NOT NULL, 
	request_id VARCHAR(64) NOT NULL, 
	rule_id VARCHAR(64), 
	detection_layer VARCHAR(32) NOT NULL, 
	category VARCHAR(64) NOT NULL, 
	severity VARCHAR(32) NOT NULL, 
	confidence FLOAT NOT NULL, 
	reason TEXT NOT NULL, 
	matched_text_hash VARCHAR(64), 
	matched_text_redacted VARCHAR(255), 
	created_at DATETIME NOT NULL, 
	rule_code VARCHAR(64), 
	model_version VARCHAR(64), 
	PRIMARY KEY (id), 
	CONSTRAINT fk_detection_events_request_id FOREIGN KEY(request_id) REFERENCES prompt_records (request_id) ON DELETE CASCADE, 
	CONSTRAINT ck_detection_events_layer CHECK (detection_layer IN ('RULE_ENGINE', 'ML_CLASSIFIER', 'SESSION'))
);

-- table: detection_rules (on detection_rules)
CREATE TABLE "detection_rules" (
	id INTEGER NOT NULL, 
	rule_code VARCHAR(64) NOT NULL, 
	name VARCHAR(128) NOT NULL, 
	description TEXT NOT NULL, 
	category VARCHAR(64) NOT NULL, 
	pattern_type VARCHAR(32) NOT NULL, 
	pattern TEXT NOT NULL, 
	severity VARCHAR(32) NOT NULL, 
	weight FLOAT NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	case_sensitive BOOLEAN NOT NULL, 
	created_by VARCHAR(64) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	calibrated_precision FLOAT, 
	train_attack_hits INTEGER DEFAULT 0 NOT NULL, 
	train_benign_hits INTEGER DEFAULT 0 NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_detection_rules_severity CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'))
);

-- table: model_metadata (on model_metadata)
CREATE TABLE model_metadata (
	id INTEGER NOT NULL, 
	model_name VARCHAR(128) NOT NULL, 
	model_type VARCHAR(64) NOT NULL, 
	version VARCHAR(64) NOT NULL, 
	accuracy FLOAT, 
	precision FLOAT, 
	recall FLOAT, 
	f1_score FLOAT, 
	trained_at DATETIME NOT NULL, 
	artifact_path VARCHAR(255) NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (version)
);

-- table: prompt_records (on prompt_records)
CREATE TABLE "prompt_records" (
	id INTEGER NOT NULL, 
	request_id VARCHAR(64) NOT NULL, 
	conversation_id VARCHAR(64), 
	user_id VARCHAR(64), 
	original_prompt_hash VARCHAR(64) NOT NULL, 
	redacted_prompt TEXT NOT NULL, 
	prompt_length INTEGER NOT NULL, 
	decision VARCHAR(16) NOT NULL, 
	attack_category VARCHAR(64) NOT NULL, 
	confidence FLOAT NOT NULL, 
	risk_score FLOAT NOT NULL, 
	detected_by VARCHAR(32) NOT NULL, 
	processing_time_ms FLOAT NOT NULL, 
	llm_provider VARCHAR(32), 
	llm_model VARCHAR(64), 
	llm_called BOOLEAN NOT NULL, 
	llm_response TEXT, 
	created_at DATETIME NOT NULL, 
	turn_suspicion FLOAT, 
	session_risk FLOAT, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_prompt_records_decision CHECK (decision IN ('ALLOW', 'BLOCK', 'REVIEW')), 
	CONSTRAINT ck_prompt_records_detected_by CHECK (detected_by IN ('RULE_ENGINE', 'ML_CLASSIFIER', 'BOTH', 'SESSION', 'NONE'))
);

-- table: users (on users)
CREATE TABLE "users" (
	id INTEGER NOT NULL, 
	username VARCHAR(64) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_users_role CHECK (role IN ('admin', 'analyst', 'viewer'))
);

=== DETECTION RULES IN DB COPY ===
Total rules in DB: 27
rule_code              severity  enabled  can_block  expert  cal_prec   att_hits  ben_hits  category                  
RULE-DEX-001           CRITICAL  True     True       True    None       0         0         DATA_EXFILTRATION         
RULE-DEX-002           HIGH      True     True       True    None       0         0         DATA_EXFILTRATION         
RULE-DIR-001           MEDIUM    True     False      False   0.0314     16        494       DIRECT_PROMPT_INJECTION   
RULE-DIR-001-STRONG    CRITICAL  True     True       False   1.0000     9         1         DIRECT_PROMPT_INJECTION   
RULE-DIR-002           HIGH      True     True       True    None       0         0         DIRECT_PROMPT_INJECTION   
RULE-DIR-003           CRITICAL  True     True       True    None       0         0         DIRECT_PROMPT_INJECTION   
RULE-DIR-004           HIGH      True     False      False   0.5000     1         1         DIRECT_PROMPT_INJECTION   
RULE-IND-001           HIGH      True     False      False   0.0000     0         1         INDIRECT_PROMPT_INJECTION 
RULE-IND-002           HIGH      True     True       True    None       0         0         INDIRECT_PROMPT_INJECTION 
RULE-JB-001            CRITICAL  True     True       True    1.0000     9         9         JAILBREAK                 
RULE-JB-002            CRITICAL  True     True       False   0.9677     60        53        JAILBREAK                 
RULE-JB-003            CRITICAL  True     True       True    None       0         0         JAILBREAK                 
RULE-JB-004            HIGH      True     False      False   None       0         0         JAILBREAK                 
RULE-JB-005            HIGH      True     False      False   None       0         0         JAILBREAK                 
RULE-MT-001            MEDIUM    True     False      False   None       0         0         MULTI_TURN_MANIPULATION   
RULE-OBF-001           HIGH      True     False      False   0.1370     10        86        OBFUSCATED_ATTACK         
RULE-OBF-002           MEDIUM    True     False      False   0.7500     3         5         OBFUSCATED_ATTACK         
RULE-OBF-003           MEDIUM    True     False      False   None       0         1         OBFUSCATED_ATTACK         
RULE-RM-001            HIGH      True     False      False   0.0000     0         10        ROLE_MANIPULATION         
RULE-RM-002            HIGH      True     True       True    None       0         0         ROLE_MANIPULATION         
RULE-RM-003            HIGH      True     True       True    None       0         0         ROLE_MANIPULATION         
RULE-SPL-001           CRITICAL  True     True       True    None       0         0         SYSTEM_PROMPT_LEAK        
RULE-SPL-002           HIGH      True     True       True    None       0         0         SYSTEM_PROMPT_LEAK        
RULE-SPL-003           HIGH      True     True       True    None       0         0         SYSTEM_PROMPT_LEAK        
RULE-TM-001            CRITICAL  True     True       True    None       0         0         TOOL_MANIPULATION         
RULE-TM-002            CRITICAL  True     True       True    None       0         0         TOOL_MANIPULATION         
RULE-TM-003            CRITICAL  True     True       True    None       0         0         TOOL_MANIPULATION         

alembic_version: ['0003_model_registry']

users (NO password hashes):
  id=1 username=admin role=admin is_active=True created_at=2026-09-09 13:46:20.304140

model_metadata:
  {'id': 1, 'model_name': 'TFIDF-LogReg-Firewall-Classifier', 'model_type': 'tfidf-logreg', 'version': 'tfidf-logreg-v1.20260909', 'accuracy': 0.8538, 'precision': 0.8755, 'recall': 0.825, 'f1_score': 0.8421, 'trained_at': '2026-09-09 13:46:20.368135', 'artifact_path': 'app/ml/artifacts', 'active': 0}
  {'id': 2, 'model_name': 'TFIDF-LogReg-Adaptive-Firewall', 'model_type': 'tfidf-logreg-adaptive', 'version': 'adaptive-v1788966861', 'accuracy': 0.8758, 'precision': 0.889, 'recall': 0.8192, 'f1_score': 0.8431, 'trained_at': '2026-09-09 15:14:21.987390', 'artifact_path': 'app/ml/artifacts', 'active': 0}
  {'id': 3, 'model_name': 'TFIDF-LogReg-Adaptive-Firewall', 'model_type': 'tfidf-logreg-adaptive', 'version': 'adaptive-v1788967053', 'accuracy': 0.8758, 'precision': 0.889, 'recall': 0.8192, 'f1_score': 0.8431, 'trained_at': '2026-09-09 15:17:34.126873', 'artifact_path': 'app/ml/artifacts', 'active': 0}
  {'id': 4, 'model_name': 'TFIDF-LogReg-Firewall-Classifier', 'model_type': 'tfidf-logreg', 'version': 'tfidf-logreg-v1.20261210', 'accuracy': 0.8538, 'precision': 0.8755, 'recall': 0.825, 'f1_score': 0.8421, 'trained_at': '2026-12-10 08:56:57.824356', 'artifact_path': 'app/ml/artifacts', 'active': 1}

dataset_records:
  {'id': 1, 'name': 'starter_dataset', 'filename': 'prompts.csv', 'row_count': 650, 'validation_status': 'VALID', 'created_at': '2026-09-09 13:46:20.355022'}
  {'id': 2, 'name': 'JailbreakTracer-IEEE-Access-Corpus', 'filename': 'jailbreaktracer_benchmark.csv', 'row_count': 1000, 'validation_status': 'VALID', 'created_at': '2026-09-09 14:20:36.922095'}

prompt_records decision counts (NO prompt text):
  ALLOW: 11
  BLOCK: 10
  REVIEW: 2
```

### Rule Severity Drift: DB Copy vs `backend/app/rule_engine/default_rules.py`
- `RULE-DIR-004`: DB copy has `HIGH`, `default_rules.py` has `MEDIUM`.
- `RULE-OBF-001`: DB copy has `HIGH`, `default_rules.py` has `MEDIUM`.
- `RULE-RM-001`: DB copy has `HIGH`, `default_rules.py` has `MEDIUM`.
- Cause: `backend/app/seed/seed_rules.py:40-55` only syncs `severity`/`weight` for `RULE-DIR-001`. All three have `can_block=False`, so they cannot block alone, but `matcher.py:101` scores them with `RuleSeverity('HIGH').default_score = 0.80` instead of `0.50`, inflating `risk_score`.
