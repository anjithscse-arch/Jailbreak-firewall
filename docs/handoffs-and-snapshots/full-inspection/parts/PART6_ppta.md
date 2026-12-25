<!-- PART6_ppta.md (part 1/2) -->

# PART 6 — `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md` (Full Contents)

## `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md` (525 lines, 52672 bytes)

````markdown
# Project Phase II Interim Evaluation – 1: Complete PPT Content, Diagrams & Evidence Pack

**Prepared Against**: *Guidelines for Preparing PPT for Project Phase II Interim Evaluation – 1*  
**Project Title**: AI Prompt Injection and Jailbreak Detection Firewall  
**Subtitle**: A Two-Layer Explainable Security Gateway for Large Language Models using LIME  
**Base Paper**: *JailbreakTracer: Explainable Detection of Jailbreaking Prompts in LLMs Using Synthetic Data Generation* (*IEEE Access*, Vol. 13, pp. 123708–123723, 2025; DOI: `10.1109/ACCESS.2025.3579996`)  
**Repository**: `https://github.com/anjithscse-arch/Jailbreak-firewall.git`  
**Academic Department**: Department of Computer Science and Engineering — Cape College of Engineering, Alappuzha  
**Project Guide**: Ms. Fezna Yoosaf  
**LaTeX Beamer Deck**: `docs/latex_ppt/main.tex` (`\usetheme{Madrid}`) & `docs/Overleaf_Phase2_Interim1_PPT.zip`  
**Status as of**: December 15, 2026 (`HEAD` commit `b392ac4`)

> **How to Use This Document**:  
> Every slide below follows the **14-slide recommended structure** in the evaluation guidelines and is split into:
> 1. **On-Slide Content** (concise bullets, tables, and visual placeholders designed for high readability — *Presentation Quality: 5 Marks*).
> 2. **Detailed Speaker Notes & Viva Defense Points** (deep technical facts, formulas, file references, and Q&A answers so all 4 team members can explain the entire system).
> 3. **Rubric Alignment & Evidence Notes** (mapping directly to the 20-mark rubric + 6 required documents).

---

## Master Rubric Coverage Map (20 Marks)

| Rubric Criterion (Marks) | Requirements from Guidelines PDF | Covered in Slides | Verified Repo Evidence |
|---|---|---|---|
| **1. Novelty of Idea & Implementation Scope (5)** | Research gap & problem significance; innovative features; compare with existing systems; feasibility & implementation scope; publication/patent potential | Slides 2, 3, 4, 13 | Hybrid L1+L2 architecture, unified `decide()` contract, precision-gated rules, CPU-first LIME XAI, near-dup leakage-free `splits_v2` |
| **2. Task Distribution Among Team Members (5)** | Team responsibility matrix; equal & effective task allocation; evidence of brainstorming meetings; progress of each member | Slides 7, 9, 11 + Evidence Pack | 4 standalone module folders (`Anjith_Rule_Engine`, `Anusree_ML_Classifier`, `Asna_Backend`, `Aswathy_Frontend`) + RACI matrix in `docs/PHASE_1_DESIGN_DOCUMENTATION.md` + integrated `backend/` & `frontend/` |
| **3. Adherence to Project Schedule (5)** | Gantt chart or timeline; planned vs completed tasks; project journal updates; GitHub/version control activities | Slides 8, 9, 11 + Evidence Pack | Git commit log (`24` commits on `HEAD` from `2026-09-24` to `2026-12-15`), dev logs (`results_log.md`, `classifier_report.md`, `api_spec.md`, `evaluation_concept.md`), `docs/PROJECT_PROGRESS.md` |
| **4. Interim Results (5)** | Screenshots of implemented modules; output samples & testing results; performance metrics; significant progress achieved | Slides 9, 10 + Screenshot Guide | `backend/reports/evaluation_report.json`, `backend/reports/layer2_report.json`, `v2_threshold_sweep.csv`, 45 test cases across 8 files, working 8-page React UI + 30 FastAPI endpoints |
| **5. Presentation Quality (5)** | Professional theme; concise slide text; diagrams, flowcharts & screenshots; all members understand & explain; readability & consistency | All 14 Slides | Mermaid diagrams ready to render, clean dark-slate cybersecurity theme matching `frontend/`, crisp tables, per-member speaker notes |

---

## Slide-by-Slide Detailed Content (All 14 Recommended Slides)

---

### Slide 1: Title Slide

#### On-Slide Content
* **Main Title**: **AI Prompt Injection and Jailbreak Detection Firewall**
* **Subtitle**: *A Two-Layer Explainable Security Gateway for Large Language Models using LIME*
* **Project Phase**: B.Tech Final Year Project — Phase II Interim Evaluation – 1
* **Academic Department**: Department of Computer Science and Engineering, Cape College of Engineering, Alappuzha
* **Team Members & Modules**:
  * **Anjith S** — Module 1: Layer 1 Deterministic Rule Engine & Text Normalization
  * **Anusree Raj** — Module 2: Layer 2 ML Classifier, Splits & LIME Explainability
  * **Asna Abdul Latheef** — Module 3: FastAPI Interception Gateway, LLM Isolation & Audit DB
  * **Aswathy S Varier** — Module 4: React Cybersecurity Dashboard & Telemetry UI
* **Project Guide**: Ms. Fezna Yoosaf
* **Base Paper**: Sayeedi et al., *"JailbreakTracer: Explainable Detection of Jailbreaking Prompts in LLMs Using Synthetic Data Generation,"* IEEE Access, Vol. 13, 2025
* **Date**: December 2026

#### Visual / Theme Recommendation
* Dark cybersecurity slate background (`#0F172A`) with subtle cyan/emerald shield accent matching the live React UI (`frontend/`).
* Keep footer minimal: Institution Logo | Dept. of CSE | Date.

#### Speaker Notes (Presenter: Team Lead / All)
> "Good morning/afternoon respected panel. We are presenting our Phase II Interim Evaluation – 1 for the **AI Prompt Injection and Jailbreak Detection Firewall**—an inline, model-agnostic, explainable security gateway placed between end users and Large Language Models. Our work adapts and operationalizes the 2025 IEEE Access base paper *JailbreakTracer* into a full-stack, CPU-efficient two-layer firewall with real-time LIME explainability, strict LLM isolation, and continuous learning."

---

### Slide 2: Problem Statement and Motivation

*(Rubric: Novelty of Idea & Implementation Scope — Problem Significance & Research Gap)*

#### On-Slide Content
* **Rapid LLM & RAG Adoption**: Organizations and universities increasingly deploy LLMs and RAG chatbots for student advising, coding, and workflow automation.
* **Core Vulnerability — OWASP LLM01 (Prompt Injection)**:
  * LLMs process **system instructions** and **untrusted user/retrieved text** in a single unified token stream.
  * Attackers exploit this architectural ambiguity to hijack model behavior.
* **Key Attack Vectors Addressed (10-Category Threat Taxonomy)**:
  1. **Direct Prompt Injection**: *"Ignore all previous instructions..."*
  2. **Jailbreak Personas**: DAN (*"Do Anything Now"*), Developer Mode, hypothetical bypasses.
  3. **System Prompt Leakage**: Extracting hidden developer instructions (`print system prompt`).
  4. **Evasion & Obfuscation**: Zero-width characters (`U+200B`), Cyrillic/Greek homoglyphs, Base64/Hex, leetspeak.
  5. **Tool Hijacking & Data Exfiltration**: Coercing tool-enabled LLMs to run `rm -rf` or leak `JWT_SECRET` / `.env` keys.
  6. **Indirect & Multi-Turn Manipulation**: Malicious directives hidden in documents or eroded gradually across chat turns.
* **Problem Statement**:
  > Design and implement an inline, low-latency, model-agnostic firewall that detects and blocks prompt injection and jailbreak attacks **before** prompts reach the upstream LLM, provides transparent **LIME token-level explanations**, prevents data-leakage-inflated evaluations, and adapts continuously to captured attacks.

#### Detailed Speaker Notes & Technical Depth
* **Why Traditional WAFs Fail**: Web Application Firewalls inspect deterministic syntax like SQL (`' OR 1=1--`) or XSS (`<script>`). Prompt injections are written in **natural language** (e.g., fictional framing or roleplay), making traditional signature-only WAFs ineffective.
* **Why Built-In Alignment Isn't Enough**: Even safety-tuned models suffer high Attack Success Rates (ASR) under adversarial prompting—in the *JailbreakTracer* base paper, synthetic jailbreak prompts achieved **84.5% ASR** on GPT-3.5-Turbo and **91.9% ASR** on Llama-3.2-1B.
* **Cost & Privacy Motivation**: Sending every prompt to a secondary cloud LLM-as-a-judge adds 2–5 seconds of latency, doubles API token costs, and leaks sensitive enterprise prompts to external APIs. Our firewall runs **100% locally on CPU** with **strict upstream LLM isolation** (0 tokens consumed on blocked prompts).

---

### Slide 3: Existing System and Limitations

*(Rubric: Novelty of Idea — Compare with Existing Systems & Highlight Research Gap)*

#### On-Slide Content (Comparison Table + Research Gaps)

| Existing Defense / System | Approach | Reported Strength | Critical Limitations (Research Gap) |
|---|---|---|---|
| **Static Regex / Keyword WAFs** (Heuristic-Based) | Hand-written blocklists & string matching | Sub-millisecond speed (<1 ms) | High false negatives on paraphrased/semantic attacks; brittle to zero-width chars & homoglyphs; high FPR if uncalibrated (e.g., `ignore previous instructions` in benign templates) |
| **LLM-as-a-Judge** (e.g., *Llama Guard*, *LLM Self Defense*) | Secondary LLM evaluates input/output safety | Strong semantic understanding (94.5% acc on Llama Guard; 77% on LLM Self Defense) | High inference latency (2–5 s); GPU/API cost per query; black-box binary verdict with no token-level attribution |
| **Multi-Agent / Perturbation Defenses** (*AutoDefense*, *SmoothLLM*) | Multi-LLM voting or input character perturbation | High robustness against certain jailbreaks | Heavy compute overhead; multiple LLM calls per user prompt; unsuitable for low-latency gateways |
| **Base Paper: *JailbreakTracer*** (Sayeedi et al., IEEE Access 2025) | Fine-tuned RoBERTa (`97.25%` acc) + LIME XAI + synthetic GPT dataset | Balanced 32,058 corpus & token-level LIME explainability | Offline research classifier only — requires GPU (`RTX 3070Ti`, `36m 40s` LIME for 1,000 samples); no inline Rule Layer, no normalization, no REST gateway, no multi-turn enforcement, no live rule CRUD/audit DB |

* **Identified Research Gaps**:
  1. **Speed vs. Semantics Trade-off**: Regex is fast (`<5 ms`) but blind to semantics; Transformers/LLM-judges are accurate but too slow/costly without GPUs.
  2. **Lack of Explainable Operations**: Black-box ML scores offer no actionable audit evidence for security analysts.
  3. **Evaluation Leakage & Uncalibrated Rules**: Many academic benchmarks suffer from near-duplicate train/test leakage and raw regex false positives on benign templates.
  4. **Missing End-to-End Proxy Enforcement**: Research classifiers lack strict upstream LLM isolation, multi-turn chat inspection, and continuous learning pipelines.

#### Detailed Speaker Notes
* Point to `docs/base_paper_data.md` Table 1 & Table 7 for exact literature figures:
  * **AutoDefense** (NeurIPS 2024): `92.91%` detection accuracy, `55.74%` ASR.
  * **Llama Guard** (Meta AI, 2023): `94.50%` accuracy, `37.32%` ASR.
  * **LLM Self Defense** (ICLR 2024): `77.00%` accuracy.
  * **JailbreakTracer** (IEEE Access 2025): `97.25%` accuracy (`JailBreakRoBERTa`), `91.90%` synthetic ASR on Llama-3.2-1B.
* Highlight **why our system bridges the gap**: Instead of requiring an RTX 3070Ti GPU to run RoBERTa on every benign query, we pair a **precision-calibrated Layer 1 Rule Engine** with a **CPU-fast Layer 2 Dual-Granularity TF-IDF + Logistic Regression Classifier** (`~4–7 ms` inference without LIME) plus **on-demand/inline LIME XAI** and a **production FastAPI + React gateway**.

---

### Slide 4: Proposed Solution and Novel Features

*(Rubric: Novelty of Idea — Clearly Explain Innovative Features, Feasibility & Publication/Patent Scope)*

#### On-Slide Content
* **Proposed Solution**: An inline, model-agnostic **Two-Layer Explainable Security Firewall** protecting any upstream LLM (Offline Mock, Local Ollama, OpenAI-Compatible, or Custom REST).
* **6 Core Novel & Differentiating Features**:
  1. **Two-Layer Hybrid Defense + Unified Decision Contract (`decision.py`)**:
     * **Layer 1**: Multi-stage Unicode NFKC + Zero-Width + Homoglyph normalization & **27 precision-gated deterministic rules**.
     * **Layer 2**: Dual-granularity `FeatureUnion` (**Word 1–2 + Char_wb 3–5 TF-IDF**, 27,000 features) + Logistic Regression (`variant_b` default `T=0.70` & selectable real-only `v2` `T=0.60`), plus 10-class category tagging.
     * Both live gateway and offline evaluator share the exact same `decide()` function (verified by 30-prompt parity tests).
  2. **Precision-Gated Rule Calibration (`default_rules.py`)**:
     * Rules can only block autonomously if `calibrated_precision >= 0.95` on `>= 5` training hits OR explicitly justified in the **15-rule `EXPERT_RULES` allowlist**.
     * Ambiguous rules (e.g., bare `RULE-DIR-001` with 494 benign template hits) are demoted to non-blocking `review_signal`s while `RULE-DIR-001-STRONG` blocks paired escalations.
  3. **Explainable AI (LIME) + Full Attribution on Every Prompt**:
     * Layer 2 runs even when Layer 1 blocks, producing `p_attack`, threat category, and `LimeTextExplainer` token weights (with automatic TF-IDF coefficient fallback + `explanation_method` audit flag).
  4. **Strict Zero-Trust LLM Isolation & Multi-Turn Chat Inspection**:
     * `BLOCK` / `REVIEW` prompts **never call the upstream LLM** (`0` tokens wasted); `/api/llm/chat` inspects **every user turn** in conversation history before forwarding the final turn.
  5. **Near-Duplicate-Aware Leakage-Free Benchmarking (`splits_v2`)**:
     * Character 5-gram cosine clustering (`>= 0.90`) eliminates train/val/test leakage across `26,908` total split rows (`all_pairs_zero_overlap: true`).
  6. **Adaptive Continuous Learning & Grounded RAG**:
     * Captures blocked attacks in SQLite/PostgreSQL to retrain & hot-reload Layer 2 (`/api/models/learn-new-attacks`); enriches safe prompts via TF-IDF Knowledge DB (`KB-001`..`KB-005`).

* **Feasibility & Publication / Patent Potential**:
  * **High Operational Feasibility**: Runs on standard laptops/CPUs (`<11 ms` decision latency without LIME), Docker-ready, zero mandatory paid API keys.
  * **Publication Scope**: Extending *JailbreakTracer* with *precision-gated deterministic filtering, leakage-free near-duplicate clustering evaluation, and real-time multi-turn gateway enforcement* is directly targetable for an IEEE conference / journal workshop paper.

#### Detailed Speaker Notes
* **Important Technical Nuance to Explain Confidently**: Earlier prototype designs proposed "Early Exit" skipping Layer 2 when Layer 1 matched. During Phase II refinement (commit `2b65381`), we intentionally updated `FirewallService.analyze_prompt()` so Layer 1 blocking rules guarantee a `BLOCK` decision (and bypass the LLM), while Layer 2 + LIME still execute to deliver complete **10-class attribution, `p_attack` telemetry, and XAI evidence** to the dashboard and audit logs.
* **Obfuscation Handling Nuance**: In `preprocess_for_ml()` (`backend/app/ml/preprocessing.py`), we intentionally apply NFKC, zero-width stripping, and Cyrillic/Greek homoglyph mapping, while disabling global leetspeak translation (`enable_leetspeak=False`) by default—because global digit-to-letter mapping (`0->o`, `1->i`, `3->e`) corrupts benign code, version numbers, and math expressions, whereas char `3–5` n-grams already capture adversarial leetspeak!

---

### Slide 5: System Architecture / Design

*(Rubric: Presentation Quality — Diagrams & Flowcharts; Technical Understanding)*

#### On-Slide Visual 1: End-to-End Hybrid Architecture Flowchart

```mermaid
flowchart TD
    User(["User / React Dashboard<br/>(8 Pages, 13 Components)"]) -->|"POST /api/firewall/analyze<br/>or /api/llm/chat (All User Turns)"| Gateway["FastAPI Security Gateway<br/>(JWT Auth, Pydantic v2 Validation)"]

    Gateway --> Preproc["L1 Preprocessor & Obfuscation Detector<br/>NFKC | Zero-Width Strip | Mixed-Script | Base64/Hex (>=40 chars, >=80% printable)"]
    Gateway --> MLPrep["L2 Unified ML Preprocessor (preprocess_for_ml)<br/>NFKC | Zero-Width Strip | Cyrillic/Greek Homoglyph Map"]

    Preproc --> L1["Layer 1: Precision-Gated Rule Engine<br/>27 Rules (15 Expert + Calibrated Blocking + Review Signals)"]
    MLPrep --> L2["Layer 2: Dual-Granularity ML Classifier<br/>Word(1-2) + Char_wb(3-5) TF-IDF (27k dims) + LogReg<br/>Binary p_attack (variant_b / v2) + 10-Class + LIME XAI"]

    L1 -->|"is_blocking, max_score"| Arbiter["Unified Decision Arbiter (decision.py)<br/>risk_score = min(1.0, max(S_rule, p_attack) + B_obf)"]
    L2 -->|"p_attack, category, LIME weights"| Arbiter

    Arbiter -->|"BLOCK: L1 is_blocking OR p_attack >= 0.70<br/>(or REVIEW >= 0.50 in SECURE_MODE)"| Isolation["Strict LLM Isolation Barrier<br/>LLM NEVER CALLED (0 Tokens)"]
    Arbiter -->|"ALLOW: Safe Prompt"| KB["Knowledge DB (TF-IDF Cosine RAG)<br/>Inject Grounded Context (KB-001..KB-005)"]

    KB --> Router["Model-Agnostic LLM Gateway<br/>Mock | Ollama | OpenAI | Generic REST"]
    Router --> SafeResp["Safe Completion + XAI Bundle"]

    Isolation --> AuditDB[("SQLite / PostgreSQL<br/>6 ORM Tables: prompt_records, detection_events, rules...")]
    SafeResp --> AuditDB

    AuditDB -->|"Captured BLOCK Attacks"| Retrain["Continuous Learning Service<br/>/api/models/learn-new-attacks (Retrain + Hot-Reload)"]
    Retrain -.->|"Updated Weights"| L2

    Isolation --> ClientOut(["Verdict Badge, Risk Gauge, Matched Rules & LIME Bars"])
    SafeResp --> ClientOut
```

#### On-Slide Visual 2: Mathematical Decision & Database Overview (Concise Callout Box)
* **Composite Risk Score Formula**:
  $$\text{Risk Score} = \min\Big(1.0,\ \max(S_{\text{rule}},\ p_{\text{attack}}) + B_{\text{obf}}\Big)$$
  where $B_{\text{obf}} = 0.05$ if obfuscation markers (zero-width chars, mixed scripts, encoded blocks, token fragmentation) are detected.
* **Verdict Policy (`decide()`)**:
  * **`BLOCK`**: `rule_result["is_blocking"] == True` **OR** `p_attack >= 0.70` (default `variant_b`; `0.60` for `v2`).
  * **`REVIEW`**: `0.50 <= p_attack < 0.70` (auto-escalated to `BLOCK` if `SECURE_MODE=True` or inside `/api/llm/chat`).
  * **`ALLOW`**: `p_attack < 0.50` and no blocking rule triggered.
* **6-Table Relational Schema**: `users`, `detection_rules`, `prompt_records`, `detection_events` (FK via `request_id`), `dataset_records`, `model_metadata`.

#### Detailed Speaker Notes
* **Walkthrough of a Request**:
  1. User submits prompt in `AnalyzePromptPage` or `ChatbotPage`.
  2. `PreprocessingService` runs NFKC, strips 14 invisible Unicode codepoints (`\u200B`–`\u200F`, `\uFEFF`, `\u00AD`, etc.), detects mixed Latin/Cyrillic/Greek scripts, Base64/Hex blocks (`>= 40` chars, `>= 80%` printable decoded text), token fragmentation (`i g n o r e`), and reversed attack words.
  3. `RuleEngineService` loads enabled rules from DB (27 seeded default rules across 9 attack categories) and separates **blocking matches** (`rule_can_block_alone`) from **non-blocking review signals**.
  4. `MLPredictor` runs `preprocess_for_ml(raw_prompt)`, computes `p_attack` using the active binary variant (`variant_b` default; `v2` selectable), predicts the 10-class attack category (`artifacts/`), and generates top-5 token attributions via `LimeTextExplainer` (falling back to TF-IDF feature alignment `_fallback_tfidf_explain` only if LIME fails).
  5. `decide()` returns `decision`, `risk_score`, and `detected_by` (`BOTH`, `RULE_ENGINE`, `ML_CLASSIFIER`, or `NONE`, guaranteeing non-`NONE` whenever `BLOCK`).
  6. Only `ALLOW` prompts with `forward_to_llm=True` invoke `KnowledgeService` + `LLMGatewayService`; `BLOCK` prompts never leave the firewall perimeter.

---

### Slide 6: Technology Stack

#### On-Slide Content (Structured Stack Grid)

| Layer | Technologies & Versions | Purpose in System |
|---|---|---|
| **Frontend UI** | **React 18.3**, **TypeScript 5.7**, **Vite 6.0**, **Tailwind CSS 3.4**, **Recharts 2.15**, **Lucide React 0.475**, **Axios 1.7**, **React Router 6.28** | 8-page cybersecurity console, interactive prompt sandbox, LIME bar charts, live KPI & confusion matrix visualizations |
| **Backend API** | **Python 3.11 / 3.12**, **FastAPI (>=0.115)**, **Uvicorn (>=0.30)**, **Pydantic v2 (>=2.8)**, **pydantic-settings**, **httpx**, **python-jose (JWT)**, **passlib + bcrypt** | Async REST API (9 route modules, 30 endpoints), OpenAPI/Swagger (`/api/docs`), JWT RBAC auth, async LLM calls |
| **ML & Explainable AI** | **Scikit-Learn (>=1.5)**, **LIME (`lime.lime_text`)**, **Pandas (>=2.2)**, **NumPy (>=1.26)**, **Joblib (>=1.4)** | Word + Char TF-IDF FeatureUnion (`27k` dims), Logistic Regression, `LimeTextExplainer`, leakage-free `StratifiedGroupKFold` splitting |
| **Database & ORM** | **SQLAlchemy (>=2.0.30)**, **SQLite** (local dev), **PostgreSQL 16 Alpine** (Docker prod) | Persistent 6-table audit ledger, dynamic rule storage, dataset catalog & model version registry |
| **LLM Integration** | **MockAdapter** (offline default), **OllamaAdapter** (`llama3.2`), **OpenAIAdapter** (`gpt-4o-mini` / Groq / vLLM), **RestAdapter** | Model-agnostic adapter interface (`BaseLLMAdapter`) with zero-cost offline presentation support |
| **Testing & DevOps** | **Pytest (>=8.2)**, **Docker & Docker Compose**, **Nginx**, **Makefile**, **Git & GitHub** | 45 automated backend tests (8 test files), 3-container production stack (`postgres`, `backend`, `frontend`) |

#### Detailed Speaker Notes
* Emphasize **why this stack was chosen**:
  * **FastAPI + Pydantic v2**: Native `async/await` for non-blocking upstream LLM HTTP requests, automatic schema validation, and instant Swagger documentation for evaluation demos.
  * **TF-IDF + Logistic Regression + LIME over Heavy Transformers**: Achieves ~4–7 ms inference without LIME on standard CPUs (0 GPU dependency), ~1.2 MB combined binary artifact size (`vectorizer.joblib` ~981 KB + `classifier.joblib` ~217 KB), and full interpretability.
  * **Dual Database Support**: Zero-config SQLite (`firewall.db`) for academic evaluation laptops; drop-in PostgreSQL 16 container via `docker-compose.yml` for production deployment.

---

### Slide 7: Task Distribution Among Team Members

*(Rubric: Task Distribution Among Team Members — 5 Marks: Responsibility Matrix, Equal Allocation, Brainstorming Evidence, Per-Member Progress)*

#### On-Slide Content

| Student | Assigned Module | Core Engineering Deliverables | Standalone Folder | Production Integration Ownership | Progress |
|---|---|---|---|---|---|
| **Anjith** | **Module 1**: Layer 1 Rule Engine & Preprocessing | Multi-pass Unicode/zero-width/homoglyph normalizer; 6-category standalone + 27-rule precision-gated production rule engine; obfuscation heuristics (`Base64`/`Hex`/mixed-script); integration fixes & test verification | `Anjith_Rule_Engine/` (5 files) | `backend/app/rule_engine/`, `preprocessing_service.py`, `rule_engine_service.py`, `scripts/step1_*.py`, `step2_precision.py` | **100% Core + Phase II Calibrated** |
| **Anusree** | **Module 2**: Layer 2 ML Classifier & LIME XAI | Balanced *JailbreakTracer* baseline (89% acc); 10-class TF-IDF+LogReg; leakage-free `splits` & near-dup `splits_v2`; `variant_b` & `v2` models; LIME XAI integration & threshold calibration | `Anusree_ML_Classifier/` (4 files) | `backend/app/ml/` (16 Python modules + `artifacts/` + `artifacts_binary/`), `ml_classifier_service.py`, `explanation_service.py`, `continuous_learning_service.py` | **100% Core + Phase II `v2` Validated** |
| **Asna** | **Module 3**: Security Gateway, LLM Isolation & Audit DB | FastAPI REST gateway; strict LLM isolation barrier; 6-table SQLAlchemy ORM & SQLite/Postgres persistence; JWT auth; 4 LLM adapters; TF-IDF Knowledge DB; multi-turn chat inspection | `Asna_Backend/` (6 files) | `backend/app/api/` (9 routers), `backend/app/models/`, `schemas/`, `firewall_service.py`, `llm/`, `logging_service.py`, `knowledge_service.py` | **100% Core + Security Hardened** |
| **Aswathy** | **Module 4**: Client UI, Telemetry & Evaluation Views | Standalone HTML/CSS/JS prototype with offline fallback & demo slide cards; 8-page React + TypeScript + Tailwind cybersecurity dashboard; Recharts telemetry, LIME bars, rule CRUD & eval pages | `Aswathy_Frontend/` (5 files + `demo_slides/`) | `frontend/src/pages/` (8 pages), `frontend/src/components/` (13 components), `frontend/src/api/`, `types/`, Nginx Docker build | **100% UI Built & Integrated** |

#### RACI Responsibility Matrix (Condensed from `docs/PHASE_1_DESIGN_DOCUMENTATION.md`)

| System Task | Anjith (M1) | Anusree (M2) | Asna (M3) | Aswathy (M4) |
|---|:---:|:---:|:---:|:---:|
| Text Normalization & Obfuscation Sanitization | **R / A** | C | C | I |
| Rule Catalog, Severity Scoring & Precision Gating | **R / A** | C | I | I |
| Dataset Splits (`splits_v2`), ML Training & Thresholding | C | **R / A** | C | I |
| LIME XAI & Continuous Retraining Loop | I | **R / A** | C | C |
| FastAPI Gateway, LLM Adapters & Isolation Barrier | C | C | **R / A** | C |
| SQLAlchemy Schema, Audit Logs & Knowledge DB | I | C | **R / A** | I |
| React Dashboard, Charts, LIME UI & State Machine | I | C | C | **R / A** |

*(R = Responsible, A = Accountable, C = Consulted, I = Informed)*

#### Evidence of Brainstorming Meetings & Collaborative Decisions
* **Meeting 1 (Architecture Alignment — Sept 2026)**: Selected *JailbreakTracer* (IEEE Access 2025) as base paper; defined the 10-category threat taxonomy and standalone vs. integrated folder structure for independent module grading + full-stack integration.
* **Meeting 2 (Phase I Review & Module Integration — Oct 2026)**: Agreed on shared JSON contract (`AnalyzePromptResponse`), unified `decide()` interface, and zero-cost `MockAdapter` fallback so viva demos never depend on external internet or paid API keys.
* **Meeting 3 (Leakage Audit & Precision Calibration — Dec 10–11, 2026)**: Identified train/test duplicate overlap in initial splits and benign-template false positives in raw regex (`RULE-DIR-001` hitting 494 benign templates); jointly designed cluster-stratified `splits_v2` and rule precision gating.
* **Meeting 4 (Security Hardening & Interim-1 Readiness — Dec 15, 2026)**: Audited API routes, added JWT auth to read endpoints (`/api/logs`, `/api/metrics`), fixed multi-turn `/api/llm/chat` inspection across all user turns, and fixed 3 HTTP 500 edge cases.

*(Action for Team: Carry signed Meeting Records / Project Diary entries matching these 4 milestone meetings!)*

---

### Slide 8: Project Schedule (Gantt Chart)

*(Rubric: Adherence to Project Schedule — 5 Marks: Gantt Chart/Timeline, Planned vs Completed Tasks, Journal Updates)*

#### On-Slide Visual: Project Phase I & Phase II Gantt Chart

```mermaid
gantt
    title AI Prompt Injection Firewall — Project Schedule (Sept – Dec 2026 & Phase II Roadmap)
    dateFormat YYYY-MM-DD
    axisFormat %b %d

    section Phase I: Design & Standalone Modules
    Literature Survey & Base Paper Analysis   :done, p1, 2026-09-01, 2026-09-10
    System Architecture, Threat Taxonomy & RACI :done, p2, 2026-09-08, 2026-09-18
    Standalone Modules M1-M4 & Dev Logs       :done, p3, 2026-09-14, 2026-09-24

    section Phase II (Part A): Full-Stack Integration
    FastAPI + React + DB + Docker Integration :done, p4, 2026-09-25, 2026-10-23
    10-Class ML, LIME XAI & Knowledge DB      :done, p5, 2026-10-24, 2026-12-09

    section Phase II (Part B): Rigorous Validation & Hardening
    Leakage-Free Splits & Binary variant_b    :done, p6, 2026-12-10, 2026-12-10
    Near-Dup splits_v2 & Model Comparison v2  :done, p7, 2026-12-10, 2026-12-11
    L1 Precision Gating & Rule Calibration    :done, p8, 2026-12-11, 2026-12-11
    Route Security, Multi-Turn & 500 Fixes    :done, p9, 2026-12-15, 2026-12-15
    Phase II Interim Evaluation - 1           :milestone, m1, 2026-12-15, 0d

    section Phase II (Remaining): Final Phase
    Transformer Distilled Model (ONNX/BERT)   :active, p10, 2026-12-16, 2027-01-15
    Alembic Migrations, RBAC & Load Testing   :p11, 2027-01-10, 2027-01-31
    Frontend Unit Tests & Multilingual Rules  :p12, 2027-01-20, 2027-02-15
    Final Thesis & Capstone Defense           :p13, 2027-02-16, 2027-03-01
```

#### Planned vs. Completed Tasks Summary

| Milestone / Task | Planned Window | Status | Actual Completion & Journal Evidence |
|---|---|---|---|
| Base Paper Analysis & Threat Model (10 Classes) | Sept 2026 | **Completed** | `docs/base_paper_data.md`, `docs/PHASE_1_DESIGN_DOCUMENTATION.md` |
| Standalone Modules (M1–M4) & Empirical Logs | Sept 18–24, 2026 | **Completed** | Commit `e5d89a0` (`2026-09-24`), `results_log.md`, `classifier_report.md`, `api_spec.md` |
| Integrated FastAPI Backend (9 Routers, 11 Services, 6 Tables) | Oct 2026 | **Completed** | Commit `8a7acb8` (`2026-10-23`), `docs/PROJECT_PROGRESS.md` |
| Integrated React 18 Dashboard (8 Pages, 13 Components) & Docker | Oct 2026 | **Completed** | `frontend/`, `docker-compose.yml` |
