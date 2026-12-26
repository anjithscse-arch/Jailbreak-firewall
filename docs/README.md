# Documentation Index

All project documentation and markdown files are organized under `docs/` by content category.

## Directory Structure

```text
docs/
├── architecture-and-design/   # System architecture, API/DB/ML specs, diagrams, Phase 1 design
├── guides-and-operations/     # Runbooks, deployment, testing, and Colab training guides
├── research-and-reports/      # Base paper analysis, capstone report, second interim report
├── presentations/             # Slide outlines, PPTX, Phase 2 Interim 1 deck, Overleaf LaTeX
├── team-modules/              # Standalone interim team module docs (by member/module)
├── progress-and-planning/     # Progress report, status checklist, prioritized backlog
├── audits-and-qa/             # Code/security audits, batch fix reports, chat/browser QA + assets
└── handoffs-and-snapshots/    # Point-in-time repo & transformer inspection snapshots
```

---

## 1. Architecture & Design (`architecture-and-design/`)

| File | Description |
|---|---|
| [architecture.md](architecture-and-design/architecture.md) | High-level two-layer pipeline, threat taxonomy, decision formula, LLM isolation, use case diagram |
| [api.md](architecture-and-design/api.md) | REST API endpoint specification |
| [database.md](architecture-and-design/database.md) | Database ER diagram and table specifications |
| [ml-pipeline.md](architecture-and-design/ml-pipeline.md) | ML feature engineering, training/validation split, LIME explainability |
| [use_case_diagram.md](architecture-and-design/use_case_diagram.md) | Minimal Mermaid & PlantUML use case diagrams |
| [LAYER_1_DESIGN_AND_PREPROCESSING.md](architecture-and-design/LAYER_1_DESIGN_AND_PREPROCESSING.md) | Layer 1 rule engine & preprocessing conceptual design spec |
| [PHASE_1_DESIGN_DOCUMENTATION.md](architecture-and-design/PHASE_1_DESIGN_DOCUMENTATION.md) | Phase 1 comprehensive architectural & module-wise design spec *(deduplicated identical copy removed from `MD files/`)* |
| [PROJECT_STRUCTURE.md](architecture-and-design/PROJECT_STRUCTURE.md) | Historical file classification & domain organization guide |

---

## 2. Guides & Operations (`guides-and-operations/`)

| File | Description |
|---|---|
| [DATABASE_RUNBOOK.md](guides-and-operations/DATABASE_RUNBOOK.md) | SQLite WAL operations, Alembic migrations, backups, health checks, pruning |
| [deployment.md](guides-and-operations/deployment.md) | Local development, Docker Compose, Ollama integration, backup/restore |
| [testing.md](guides-and-operations/testing.md) | Automated `pytest` testing guide & coverage matrix |
| [colab_train.md](guides-and-operations/colab_train.md) | Google Colab T4 GPU guide for training RoBERTa/DistilRoBERTa candidates (`backend/ml_colab/`) |
| [TEAM_LEARNING_GUIDE.md](guides-and-operations/TEAM_LEARNING_GUIDE.md) | **Self-contained, zero-link 8-module team handbook** (Core, Layer 1, Layer 2, LIME, Continuous Learning, Backend, Frontend, Testing/Ops/Viva — shareable as a single offline file) |

---

## 3. Research & Reports (`research-and-reports/`)

| File | Description |
|---|---|
| [base_paper_data.md](research-and-reports/base_paper_data.md) | Reference notes, equations, tables, and benchmarks for *JailbreakTracer* (IEEE Access 2025) |
| [project-report.md](research-and-reports/project-report.md) | Academic capstone project report |
| [second_interim.md](research-and-reports/second_interim.md) | Second interim technical documentation & system architecture report |

---

## 4. Presentations (`presentations/`)

| File / Folder | Description |
|---|---|
| [presentation_slides.md](presentations/presentation_slides.md) | Final-year presentation slide outline & speaker notes |
| [presentation_slides.pptx](presentations/presentation_slides.pptx) | PowerPoint slide deck |
| [PHASE_2_INTERIM_1_PPT_CONTENT.md](presentations/PHASE_2_INTERIM_1_PPT_CONTENT.md) | Phase II Interim Evaluation – 1 slide content, diagrams & evidence pack |
| [Overleaf_Phase2_Interim1_PPT.zip](presentations/Overleaf_Phase2_Interim1_PPT.zip) | Packaged Overleaf zip for Phase II Interim Evaluation – 1 |
| [latex_ppt/](presentations/latex_ppt/) | LaTeX Beamer source (`main.tex`, `references.bib`, [README.md](presentations/latex_ppt/README.md)) |

---

## 5. Team Modules (`team-modules/`)

Individual interim deliverable docs grouped per member folder (avoiding collisions across the four `pseudocode_presentation.md` files). Code prototypes remain in their top-level team folders.

| Module | Files |
|---|---|
| **Anjith — Rule Engine** (`team-modules/anjith-rule-engine/`) | [pseudocode_presentation.md](team-modules/anjith-rule-engine/pseudocode_presentation.md), [results_log.md](team-modules/anjith-rule-engine/results_log.md) |
| **Anusree — ML Classifier** (`team-modules/anusree-ml-classifier/`) | [classifier_report.md](team-modules/anusree-ml-classifier/classifier_report.md), [pseudocode_presentation.md](team-modules/anusree-ml-classifier/pseudocode_presentation.md) |
| **Asna — Backend** (`team-modules/asna-backend/`) | [api_spec.md](team-modules/asna-backend/api_spec.md), [pseudocode_presentation.md](team-modules/asna-backend/pseudocode_presentation.md) |
| **Aswathy — Frontend** (`team-modules/aswathy-frontend/`) | [evaluation_concept.md](team-modules/aswathy-frontend/evaluation_concept.md), [pseudocode_presentation.md](team-modules/aswathy-frontend/pseudocode_presentation.md) |

---

## 6. Progress & Planning (`progress-and-planning/`)

| File | Description |
|---|---|
| [COMPLETE_PROJECT_GUIDE.md](progress-and-planning/COMPLETE_PROJECT_GUIDE.md) | **Self-contained single-file engineering encyclopedia from zero (`e5d89a0`) to `a26044d`** (Sections 1–21: exact values, regexes, tables, schemas, all 32 IEEE refs, verbatim configs/deps/adapters, full `module12`/`12b` reports, core service walkthroughs, 204 test assertions, QA corpora incl. 210-row `chat_test.md`, label-noise guard audit, ethics/publication framing, unverified matrix, all 12 `multiturn_eval` scenarios, all 6 verbatim audit/QA reports, viva prep pack & slide-by-slide deck script — zero outbound doc links) |
| [PROJECT_PROGRESS.md](progress-and-planning/PROJECT_PROGRESS.md) | Historical project progress report (last updated Oct 23, 2026 — superseded by guide above) |
| [PROJECT_STATUS_CHECKLIST.md](progress-and-planning/PROJECT_STATUS_CHECKLIST.md) | Area-by-area completion checklist (snapshot `c7a74d3`) |
| [PENDING_WORK_BY_PRIORITY.md](progress-and-planning/PENDING_WORK_BY_PRIORITY.md) | Prioritized pending work backlog P0–P4 (snapshot `5017ce9`) |

---

## 7. Audits & QA (`audits-and-qa/`)

| File / Folder | Description |
|---|---|
| [full_audit.md](audits-and-qa/full_audit.md) | Full audit report (`integration` @ `5856a69`) |
| [MODULE13.md](audits-and-qa/MODULE13.md) | Module 13 review (`fix/module-13-security`) |
| [followup_report.md](audits-and-qa/followup_report.md) | Follow-up report on regex timeout fail-closed fix (`bf37bca` / `5b9ba99`) |
| [batch2_report.md](audits-and-qa/batch2_report.md) | Batch 2 privacy, English detection & seed sync report (`F-02`, `F-06`, `P1-4`) |
| [batch3_report.md](audits-and-qa/batch3_report.md) | Batch 3 responsive UI, auth-aware chrome, LRU limiter & redaction report (`8e14f21`) |
| [chat_test.md](audits-and-qa/chat_test.md) | Ordinary chat firewall test report (120 singles + 10×8 conversations + 10 controls) |
| [prepush_report.md](audits-and-qa/prepush_report.md) | Pre-push verification report including headless Chromium QA |
| [project_answers.md](audits-and-qa/project_answers.md) | Independent 73-question code, data, security & evaluation audit (`2026-12-26`, read-only verification @ `a26044d`) |
| [assets/](audits-and-qa/assets/) | Companion QA artifacts: `batch2_eval_prompts.json`, `module15_sanity_set.csv`, `batch3_shots/`, `browser_qa/` |

---

## 8. Handoffs & Snapshots (`handoffs-and-snapshots/`)

Read-only point-in-time code/repo inspection dumps (kept intact for historical traceability; untracked in git).

| File / Folder | Description |
|---|---|
| [CODE_HANDOFF_PARTS_1_TO_10.md](handoffs-and-snapshots/CODE_HANDOFF_PARTS_1_TO_10.md) | Complete code handoff & module-wise analysis (Parts 1–10) |
| [full-inspection/FULL_HANDOFF_REPORT.md](handoffs-and-snapshots/full-inspection/FULL_HANDOFF_REPORT.md) | Combined single-file full read-only inspection report (Parts 1–7) |
| [full-inspection/parts/](handoffs-and-snapshots/full-inspection/parts/) | Individual split files (`PART1.md`–`PART7.md`, `PART6_claims.md`, `PART6_ppt*.md`, `PART6_progress*.md`) |
| [transformer-inspection/TRANSFORMER_FULL.md](handoffs-and-snapshots/transformer-inspection/TRANSFORMER_FULL.md) | Combined transformer scoring & integration inspection report (Parts 1–5) |
| [transformer-inspection/parts/](handoffs-and-snapshots/transformer-inspection/parts/) | Individual split files (`TRANSFORMER.md`, `TRANSFORMER_2.md`–`TRANSFORMER_5.md`) |

---

## Files Intentionally Kept Outside `docs/`

| Path | Reason |
|---|---|
| [../README.md](../README.md) | Standard repository root entry point |
| [../backend/reports/module12_eval.md](../backend/reports/module12_eval.md) | Generated evaluation output asserted by `eval_probs.py`, `test_retrain_v3.py`, and `test_score_candidates.py` |
| [../backend/reports/module12b_eval.md](../backend/reports/module12b_eval.md) | Generated evaluation output asserted by `score_candidates.py` and `test_score_candidates.py` |
| `DATABASE/Necent based DB/README.md` | Gitignored external raw dataset README |
| `_backup_before_audit/` | Gitignored audit backup snapshot |
| `.pytest_cache/`, `backend/.pytest_cache/` | Auto-generated pytest cache READMEs |
