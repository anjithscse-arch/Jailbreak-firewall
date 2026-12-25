<!-- PART6_progressb.md (part 2/2) -->

| `preprocessing_service.py` | Text normalization + obfuscation detection |
| `rule_engine_service.py` | Dynamic rule loading from DB + pattern matching |
| `ml_classifier_service.py` | Model loading + inference via joblib pipeline |
| `explanation_service.py` | Human-readable verdict summaries + feature attribution |
| `llm_gateway_service.py` | LLM adapter dispatcher (selects correct adapter) |
| `logging_service.py` | Database audit recording (prompt_records + detection_events) |
| `metrics_service.py` | KPI computation (total, blocked, allowed, avg latency) |
| `dataset_service.py` | Dataset stats and sample management |
| `knowledge_service.py` | RAG-style context retrieval for LLM grounding |
| `continuous_learning_service.py` | Model retraining triggers (framework in place) |

### Production Rule Engine (`rule_engine/`)

The production rule engine has **5 specialized files** vs. the standalone's 2:

| File | Purpose |
|:---|:---|
| `default_rules.py` | **18+ rules** across all 10 attack categories (vs. 6 in standalone) |
| `matcher.py` | Pattern matching with multi-strategy support (keyword, phrase, regex, structural) |
| `normalizer.py` | Production-grade normalizer |
| `obfuscation.py` | Advanced obfuscation detection (base64, unicode encoding, mixed scripts) |
| `scorer.py` | Severity-weighted scoring with configurable thresholds |

### Production ML Pipeline (`ml/`)

| File | Purpose |
|:---|:---|
| `train.py` | Training: loads CSV -> FeatureUnion (word 1-2 + char 3-5) -> CalibratedClassifierCV -> save |
| `predict.py` | Inference: load model -> predict class + probabilities for all 10 categories |
| `evaluate.py` | Benchmark evaluation: accuracy, precision, recall, F1, confusion matrix |
| `explain.py` | Feature attribution: top N contributing TF-IDF tokens with direction flags |
| `preprocessing.py` | ML-specific text cleaning before vectorization |
| `artifacts/` | Stored model .joblib files |

---

## 11. Production Frontend — React Dashboard

### Status: COMPLETED

### 8 Pages

| Page | Route | What It Does |
|:---|:---|:---|
| **LoginPage** | /login | JWT login form with username/password fields |
| **DashboardPage** | / | KPI cards (Total Prompts, Blocked, Allowed, Avg Latency) + traffic charts |
| **AnalyzePromptPage** | /analyze | Prompt sandbox with preset attack buttons + real-time verdict display |
| **ChatbotPage** | /chat | Interactive LLM chat that goes through the firewall |
| **LogsPage** | /logs | Paginated audit table with search, filter by decision, CSV export |
| **RulesPage** | /rules | Rule CRUD manager with toggle enable/disable + ad-hoc pattern test |
| **EvaluationPage** | /evaluation | Side-by-side benchmark comparison (Rule vs ML vs Hybrid) + confusion matrix |
| **SettingsPage** | /settings | System configuration (thresholds, LLM provider, secure mode) |

### 13 Reusable Components

Header, Sidebar, Layout, MetricsCard, DecisionBadge, ConfidenceBar, MatchedRules, ExplanationPanel, AttackCategoryChart, LatencyChart, LoadingSpinner, EmptyState, ErrorMessage

---

## 12. Database Design & Schema

### 6 SQLAlchemy Models

| Model | Table | Key Columns |
|:---|:---|:---|
| User | users | id, username, hashed_password, role (admin/analyst/viewer), is_active |
| PromptRecord | prompt_records | id, request_id, prompt, decision, attack_category, confidence, risk_score, detected_by, processing_time_ms, llm_provider, llm_called, llm_response, created_at |
| DetectionEvent | detection_events | id, prompt_record_id (FK), layer, category, severity, score, matched_pattern, description |
| Rule | rules | id, name, category, pattern_type, pattern, severity, score, is_enabled, description |
| ModelMetadata | model_metadata | id, model_name, version, accuracy, precision, recall, f1, training_samples, file_path |
| DatasetRecord | dataset_records | id, name, total_samples, attack_samples, benign_samples, source |

---

## 13. LLM Gateway — Model-Agnostic Adapter System

The firewall supports 4 LLM backends via an adapter pattern:

| Adapter | Config (LLM_PROVIDER=) | Description |
|:---|:---|:---|
| MockAdapter | mock | Returns simulated responses with fake latency. **Default. Zero cost.** |
| OllamaAdapter | ollama | Calls local Ollama API at OLLAMA_BASE_URL. Supports llama3.2, mistral, phi. |
| OpenAIAdapter | openai | Calls OpenAI-compatible APIs (GPT-4o, Groq, vLLM). Requires OPENAI_API_KEY. |
| RestAdapter | rest | Calls any generic REST endpoint at REST_LLM_URL. |

All adapters implement `BaseLLMAdapter` with a unified `async call(prompt, model)` interface.

> **Critical Security Guarantee**: If a prompt is BLOCKED, the LLM adapter is **never invoked**. The gateway function is completely bypassed. This is enforced in `firewall_service.py` line 207: `if decision == FirewallDecision.ALLOW.value and request.forward_to_llm`.

---

## 14. Test Suite — 31 Passing Tests

Located in `backend/app/tests/`. Run with:
```bash
cd backend
pytest -v
```

| Test File | # Tests | What It Covers |
|:---|:---:|:---|
| test_health.py | 2 | Health endpoint status and response format |
| test_normalizer.py | 7 | NFKC, zero-width strip, homoglyph mapping, edge cases |
| test_rule_engine.py | 6 | All 6 rule categories: override, DAN, leak, role, bypass, tool |
| test_ml_classifier.py | 4 | Model loading, prediction format, probability ranges |
| test_firewall_pipeline.py | 5 | End-to-end: benign pass, attack block, LLM isolation |
| test_api.py | 7 | Auth login, firewall analyze, logs, metrics endpoints |

---

## 15. Datasets Used

| Dataset | Location | Samples | Source |
|:---|:---|:---:|:---|
| JailbreakTracer Benchmark | backend/data/jailbreaktracer_benchmark.csv | 1,000 | IEEE Access 2025 paper |
| Curated Firewall Prompts | backend/data/prompts.csv | 650 | Custom: 550 attacks + 100 benign |
| Attack Prompts | backend/data/attack_prompts.csv | ~850 | Aggregated attack collection |
| Benign Prompts | backend/data/benign_prompts.csv | ~120 | Clean conversation queries |
| Evaluation Prompts | backend/data/evaluation_prompts.csv | ~200 | Benchmark evaluation set |
| Raw JailbreakTracer Corpus | DATABASE/Dataset.zip | ~32,000 | Full base paper corpus (compressed) |

---

## 16. Benchmark Results (Empirical)

### Combined Two-Layer Hybrid Firewall Performance (See `backend/reports/evaluation_report.json`)

Leakage-free benchmark on `backend/data/splits/real_test.csv` (`n=484`, frozen binary `variant_b`, threshold `T=0.70`, `seed=42`):

| Metric | Rule Engine Only | ML Classifier Only (`p_attack >= 0.70`) | **Two-Layer Hybrid** |
|:---|:---:|:---:|:---:|
| **TP / FP / TN / FN** | 27 / 22 / 251 / 184 | 143 / 9 / 264 / 68 | 145 / 29 / 244 / 66 |
| **Precision** | 0.5510 | **0.9408** | 0.8333 |
| **Recall** | 0.1280 | 0.6777 | **0.6872** |
| **F1-Score** | 0.2077 | **0.7879** | 0.7532 |
| **False-Positive Rate** | 0.0806 | **0.0330** | 0.1062 |
| **Avg Latency (no LIME / with LIME)** | **3.69 ms** / N/A | 6.98 ms / 939.37 ms | 10.68 ms / 943.07 ms |
| **P95 Latency (no LIME / with LIME)** | **11.43 ms** / N/A | 14.68 ms / 2451.74 ms | 26.86 ms / 2460.60 ms |

*(Separate in-distribution check on `backend/data/splits/synthetic_test.csv`, `n=130`: Combined Precision `1.0000`, Recall `0.9182`, F1 `0.9573`, FPR `0.0000`, avg latency `3.07 ms` without LIME / `68.59 ms` with LIME.)*

---

## 17. Docker & Deployment

### Docker Compose Stack (3 services)

```yaml
services:
  postgres:      # PostgreSQL 16 Alpine (production database)
  backend:       # FastAPI (depends on postgres)
  frontend:      # Nginx serving React build (depends on backend)
```

### Commands
```bash
docker compose up --build -d    # Start everything
docker compose ps               # Check status
docker compose logs -f backend   # View logs
docker compose down              # Stop
```

### Dockerfiles
- **Backend**: `backend/Dockerfile` — Python 3.12 base, pip install, uvicorn CMD
- **Frontend**: `frontend/Dockerfile` — Node build stage -> Nginx serve stage

---

## 18. Configuration & Environment Variables

All configuration is in `.env` (loaded by `pydantic-settings`):

| Variable | Default | Purpose |
|:---|:---|:---|
| DATABASE_URL | sqlite:///./firewall.db | Database connection string |
| JWT_SECRET_KEY | (change in production) | Secret for JWT token signing |
| JWT_ALGORITHM | HS256 | JWT algorithm |
| ACCESS_TOKEN_EXPIRE_MINUTES | 120 | Token validity period |
| DEFAULT_ML_THRESHOLD | 0.70 | Risk score threshold for BLOCK |
| REVIEW_THRESHOLD | 0.50 | Risk score threshold for REVIEW |
| SECURE_MODE | false | If true, REVIEW becomes auto-BLOCK |
| LLM_PROVIDER | mock | Which LLM adapter to use |
| OLLAMA_BASE_URL | http://localhost:11434 | Ollama API URL |
| OLLAMA_MODEL | llama3.2 | Default Ollama model |
| OPENAI_API_KEY | (empty) | OpenAI API key |
| OPENAI_MODEL | gpt-4o-mini | Default OpenAI model |
| MAX_PROMPT_LENGTH | 10000 | Max characters per prompt |
| CORS_ORIGINS | localhost:5173,... | Allowed CORS origins |

---

## 19. Documentation Created So Far

| Document | Location | Size | Content |
|:---|:---|:---:|:---|
| README.md | Root | 15.5KB | Full project overview, setup, demo script, results |
| architecture.md | docs/ | 6KB | Architecture diagrams (Mermaid), threat taxonomy |
| base_paper_data.md | docs/ | 18KB | Complete base paper reference, equations, tables |
| project-report.md | docs/ | 8.6KB | Academic capstone report |
| PHASE_1_DESIGN_DOCUMENTATION.md | docs/ | 49KB | Phase 1 comprehensive design spec |
| second_interim.md | MD files/ | 37KB | Second interim review technical report |
| PROJECT_STRUCTURE.md | MD files/ | 7.7KB | Directory structure breakdown |
| LAYER_1_DESIGN_AND_PREPROCESSING.md | MD files/ | 10KB | Layer 1 design details |
| Anjith pseudocode | Anjith_Rule_Engine/ | 5KB | Algorithm 1 for presentation |
| Anjith results_log | Anjith_Rule_Engine/ | 5KB | Rule engine benchmark results |
| Anusree pseudocode | Anusree_ML_Classifier/ | 5KB | Algorithm 2 for presentation |
| Anusree classifier_report | Anusree_ML_Classifier/ | 4KB | ML baseline results |
| Asna pseudocode | Asna_Backend/ | 5.3KB | Algorithm 3 for presentation |
| Asna api_spec | Asna_Backend/ | 3.6KB | API specification with curl examples |
| Aswathy pseudocode | Aswathy_Frontend/ | 5.5KB | Algorithm 4 for presentation |
| Aswathy evaluation_concept | Aswathy_Frontend/ | 4.8KB | Evaluation module wireframe spec |
| presentation_slides.pptx | docs/ | 373KB | PowerPoint presentation |

---

## 20. What Is FULLY COMPLETED

| Component | Status | Details |
|:---|:---:|:---|
| Text Normalization (NFKC + ZeroWidth + Homoglyph) | Done | Both standalone & production versions |
| Rule Engine (6 regex categories + severity scoring) | Done | Standalone (6 rules) + Production (18+ rules) |
| ML Classifier Baseline (TF-IDF + LogReg, 89% accuracy) | Done | Trained, serialized, integrated |
| Production ML Pipeline (train/predict/evaluate/explain) | Done | Multi-class 10-category with feature attribution |
| FastAPI Backend (9 route groups, 11 services) | Done | Full modular architecture |
| JWT Authentication (bcrypt + JWT Bearer tokens) | Done | Login, register, protected routes |
| SQLAlchemy ORM Models (6 tables) | Done | User, PromptRecord, DetectionEvent, Rule, ModelMeta, Dataset |
| Database Seeding (admin user + rules + dataset) | Done | python -m app.seed.seed_database |
| LLM Gateway Adapters (Mock/Ollama/OpenAI/REST) | Done | All 4 adapters implemented |
| Hybrid Risk Aggregation Formula | Done | With consensus + obfuscation bonuses |
| Explainability Engine (human summaries + top features) | Done | Integrated into every response |
| Audit Logging (full transaction recording) | Done | PromptRecords + linked DetectionEvents |
| React Frontend (8 pages, 13 components) | Done | Login, Dashboard, Sandbox, Chat, Logs, Rules, Eval, Settings |
| Automated Test Suite (31/31 passing) | Done | Health, normalizer, rules, ML, pipeline, API tests |
| Docker Compose (Postgres + Backend + Frontend) | Done | Production-ready multi-container stack |
| Swagger/OpenAPI Documentation | Done | Auto-generated at /api/docs |
| Academic Documentation Suite | Done | Report, architecture, pseudocode, slides |
| Presentation Materials | Done | .pptx file + slide content MD |
| All 4 Individual Module Pseudocodes | Done | Algorithms 1-4 with viva defense points |
| Default Admin Credentials | Done | username: admin, password: see ADMIN_PASSWORD in your .env |

---

## 21. What Is PENDING / Remaining Work

### Priority 1: High Impact (Planned in Base Paper Roadmap)

| Task | Description | Owner | Estimated Effort |
|:---|:---|:---|:---|
| **Transformer Fine-Tuning** | Fine-tune RoBERTa/DeBERTa on JailbreakTracer corpus to reach 97.25% accuracy (base paper target). Replace LogReg with transformer model. | Anusree | 3-5 days |
| **LIME XAI Integration** | Add lime.lime_text.LimeTextExplainer for visual token-level attribution bar charts in the frontend. | Anusree + Aswathy | 2-3 days |
| **Multi-Class Classification** | Expand ML from binary (benign/attack) to full 10-class taxonomy classification. Current production pipeline has framework for 10 classes but standalone baseline is binary. | Anusree | 2 days |

### Priority 2: Enhancements

| Task | Description | Owner | Estimated Effort |
|:---|:---|:---|:---|
| **Alembic Migrations** | Set up proper database migration chain (Alembic is in requirements but not configured). Currently tables are created via create_all(). | Asna | 1 day |
| **Continuous Learning** | continuous_learning_service.py has framework but needs actual retraining triggers and model hot-swap. | Anusree + Asna | 2-3 days |
| **Rate Limiting** | Add request rate limiting to prevent API abuse. | Asna | 0.5 day |
| **Role-Based Access Control** | Backend has UserRole enum (admin/analyst/viewer) but granular permission checks per endpoint are not fully enforced. | Asna | 1 day |
| **Frontend Unit Tests** | No frontend test suite exists. Add Jest/Vitest + React Testing Library. | Aswathy | 2-3 days |
| **Knowledge Base Population** | knowledge_service.py exists for RAG-style context retrieval but the knowledge base has no content populated. | All | 1 day |
| **WebSocket Real-Time Updates** | Audit logs page currently polls. Could upgrade to WebSocket for live push notifications. | Asna + Aswathy | 1-2 days |
| **Batch Prompt Analysis** | /api/firewall/analyze handles single prompts. Add batch endpoint for CSV upload analysis. | Asna | 1 day |
| **Multi-Turn Context Tracking** | MULTI_TURN_MANIPULATION detection currently works on single prompts. Needs session-level conversation memory. | Anjith | 2-3 days |

### Priority 3: Polish & Production Readiness

| Task | Description |
|:---|:---|
| **HTTPS/TLS** | Currently HTTP only. Need SSL certificates for production. |
| **Logging Framework** | Uses basic Python logging. Could upgrade to structured JSON logging. |
| **CI/CD Pipeline** | No GitHub Actions or GitLab CI configured. |
| **Multilingual Support** | All rules and training data are English-only. |
| **ONNX Runtime Optimization** | Export model to ONNX for edge/mobile deployment. |
| **Performance Profiling** | No formal load testing (e.g., Locust, k6). |
| **Frontend Error Boundaries** | No React error boundaries for crash resilience. |

---

## 22. How to Set Up & Run the Project

### Prerequisites
- Python 3.11+ installed
- Node.js 18+ and npm 9+ installed
- Git installed

### Step 1: Clone & Configure
```bash
git clone <repo-url>
cd PI_fireWall
cp .env.example .env
# Default .env works out of the box (SQLite + Mock LLM)
```

### Step 2: Backend Setup
```bash
cd backend
pip install -r requirements.txt

# Seed database (creates admin user, rules, trains ML model)
python -m app.seed.seed_database

# Start backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Backend available at: **http://localhost:8000**
Swagger API docs at: **http://localhost:8000/api/docs**

### Step 3: Frontend Setup (in a new terminal)
```bash
cd frontend
npm install
npm run dev
```
Frontend available at: **http://localhost:5173**

### Step 4: Login
- Username: `admin`
- Password: see `ADMIN_PASSWORD` in your `.env`

### Using Makefile Shortcuts
```bash
make install       # pip install backend requirements
make seed          # Seed database
make train         # Train/retrain ML model
make test          # Run pytest
make run-backend   # Start FastAPI
make run-frontend  # Start Vite dev server
make docker-up     # Build & start Docker containers
make docker-down   # Stop Docker containers
```

---

## 23. Key Design Decisions & Rationale

| Decision | Why |
|:---|:---|
| **Two-Layer Architecture** | Rules catch known patterns fast (<0.05ms); ML catches novel/paraphrased attacks. Neither alone is sufficient. |
| **Rule Blocking + Full Explainability** | Layer 1 blocking rules guarantee an immediate `BLOCK` verdict (LLM never called), while Layer 2 + LIME still execute for complete threat categorization and audit explanations. |
| **LLM Never Called for BLOCKED Prompts** | Core security guarantee: prevents token waste, context poisoning, and data exfiltration through the LLM. |
| **TF-IDF + LogReg as Baseline** | Interpretable, fast, small model size. Provides a rigorous statistical baseline before trying transformers. |
| **Composite Risk Score (not binary)** | Allows fine-grained thresholding: admins can tune sensitivity via DEFAULT_ML_THRESHOLD and REVIEW_THRESHOLD. |
| **Mock LLM as Default** | Enables zero-cost demonstration without requiring API keys or GPU hardware. |
| **FastAPI over Flask/Django** | Async support, auto OpenAPI docs, Pydantic validation, modern Python typing. |
| **SQLite Default, Postgres for Docker** | Zero-config local development; production-grade Docker deployment. |
| **Individual Module Folders** | Each team member can independently demo and explain their work for academic grading. |
| **Separate Standalone vs. Production Code** | Standalone folders are for individual module demonstrations; backend/ + frontend/ is the integrated product. |

---

## 24. Known Issues & Limitations

1. **Research Prototype**: This is an academic security gate. Highly novel zero-day jailbreak prompts may still evade the classifier.
2. **English Only**: All rules and training data are English-language. Non-English attacks are not covered.
3. **Binary vs. Multi-Class**: Standalone ML baseline is binary (benign/attack). Production pipeline supports 10-class but needs more diverse training data per category.
4. **No Real-Time Learning**: The model is static after training. The continuous_learning_service.py framework exists but isn't wired to actual retraining triggers.
5. **SECURE_MODE**: When SECURE_MODE=true, REVIEW prompts auto-escalate to BLOCK. This may cause higher false positives for edge-case prompts.
6. **Git History**: Only 2 commits in the repository (initial + documentation refactor).
7. **No Alembic Migrations**: Schema changes require manual drop_all() + create_all().
8. **Frontend Build**: dist/ directory exists but may be stale. Run `npm run build` to regenerate.

---

## 25. File-by-File Reference Index

### Root Files
| File | Lines | Purpose |
|:---|:---:|:---|
| .env.example | 42 | Environment variable template |
| Makefile | 38 | Build/run shortcuts |
| docker-compose.yml | 62 | Docker orchestration (Postgres + Backend + Frontend) |
| README.md | 340 | Complete project documentation |
| LICENSE | — | MIT License |

### Anjith_Rule_Engine/ (5 files)
| File | Lines | Purpose |
|:---|:---:|:---|
| normalizer.py | 87 | Unicode NFKC + zero-width + homoglyph + leet normalization |
| rules.py | 284 | 6 compiled regex matchers + severity scoring + evaluate_rules() |
| test_rules.py | 152 | Benchmark eval across 1,650 prompts (TP/FP/TN/FN + latency) |
| pseudocode_presentation.md | 92 | Algorithm 1 + viva explanation |
| results_log.md | 74 | Empirical benchmark results log |

### Anusree_ML_Classifier/ (4 files)
| File | Lines | Purpose |
|:---|:---:|:---|
| train_baseline.py | 187 | Full training pipeline: load -> split -> TF-IDF -> LogReg -> eval -> save |
| baseline_classifier.joblib | — | Serialized model (434KB) |
| classifier_report.md | 80 | Results: 89% acc, 89.8% prec, 88% recall |
| pseudocode_presentation.md | 89 | Algorithm 2 + viva explanation |

### Asna_Backend/ (6 files)
| File | Lines | Purpose |
|:---|:---:|:---|
| main.py | 148 | FastAPI app: /check-prompt, /logs, /health |
| database.py | 89 | SQLite: init_db, log_request, get_recent_logs |
| requirements.txt | 3 | fastapi, uvicorn, pydantic |
| api_spec.md | 141 | API spec with curl examples |
| pseudocode_presentation.md | 112 | Algorithm 3 + viva explanation |
| firewall_logs.db | — | SQLite database (12KB) |

### Aswathy_Frontend/ (5 files + 1 dir)
| File | Lines | Purpose |
|:---|:---:|:---|
| index.html | ~300 | Main HTML: prompt input, verdict banner, audit table |
| app.js | ~300 | JS: API fetch, fallback simulator, DOM rendering |
| style.css | ~280 | CSS: dark theme, animations, responsive layout |
| demo_slides/ | — | 3 presentation slide cards |
| evaluation_concept.md | 98 | Evaluation wireframe specification |
| pseudocode_presentation.md | 103 | Algorithm 4 + viva explanation |

### backend/app/ (Key Files)
| File | Lines | Purpose |
|:---|:---:|:---|
| main.py | 116 | FastAPI entrypoint with lifespan + exception handlers |
| config.py | 93 | Pydantic Settings (loads .env) |
| database.py | ~50 | SQLAlchemy engine & session factory |
| dependencies.py | ~80 | FastAPI Depends() injection for DB + auth |
| services/firewall_service.py | 290 | Core two-layer pipeline orchestrator |
| rule_engine/default_rules.py | ~500 | 18+ production regex rules |
| ml/train.py | ~180 | Production training pipeline |
| ml/predict.py | ~120 | Live inference with 10-class probabilities |
| ml/explain.py | ~150 | TF-IDF feature attribution |
| llm/mock_adapter.py | ~50 | Mock LLM adapter |
| llm/ollama_adapter.py | ~80 | Ollama local LLM adapter |
| llm/openai_adapter.py | ~85 | OpenAI-compatible adapter |
| seed/seed_database.py | ~100 | Master seeder: admin + rules + model |

### frontend/src/ (Key Files)
| File | Size | Purpose |
|:---|:---:|:---|
| App.tsx | 1.4KB | Root component + React Router |
| pages/DashboardPage.tsx | 11KB | KPI dashboard with Recharts |
| pages/AnalyzePromptPage.tsx | 16KB | Prompt sandbox with presets |
| pages/ChatbotPage.tsx | 18KB | LLM chat interface |
| pages/LogsPage.tsx | 19KB | Audit log table + filters + CSV export |
| pages/RulesPage.tsx | 23KB | Rule CRUD manager |
| pages/EvaluationPage.tsx | 13KB | Benchmark comparison visualization |
| pages/SettingsPage.tsx | 11KB | System configuration |
| pages/LoginPage.tsx | 5KB | Authentication form |
| components/Sidebar.tsx | 3.8KB | Navigation sidebar |

---

> **This document is self-contained.** A new team member reading only this file should be able to understand the entire project's purpose, architecture, current state, what has been built, what is remaining, and how to pick up where the work left off.

````

