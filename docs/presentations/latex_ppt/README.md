# Overleaf LaTeX Beamer PPT — Phase II Interim Evaluation – 1

Upload `main.tex` and `references.bib` (or the packaged zip `docs/presentations/Overleaf_Phase2_Interim1_PPT.zip`) directly to Overleaf with **pdfLaTeX** enabled.

## What Was Fixed & Aligned from the Uploaded Template
1. **Strictly Kept Template Theme & Structure**: Uses `\documentclass{beamer}`, `\usetheme{Madrid}`, standard TeXLive packages, the exact 8 section headers (`Introduction`, `Literature Review`, `Methodology`, `Implementation`, `Results`, `Conclusion`, `Future Scope`, `References`), and your exact team/college/guide metadata.
2. **Corrected System Architecture Diagram (TikZ)**: Replaced the overflowing 5-box serial chain with a compact parallel-branch diagram matching `FirewallService.analyze_prompt()` (`backend/app/services/firewall_service.py`):
   - `PreprocessingService` + Layer 1 (27 precision-gated rules) and `preprocess_for_ml` + Layer 2 (`variant_b`/`v2` binary + 10-class + LIME) run on every prompt and feed into shared `decide()`.
   - `BLOCK`/`REVIEW` paths bypass the upstream LLM (0 tokens), log to the 6-table DB, and feed Continuous Learning (`/api/models/learn-new-attacks`).
   - `ALLOW` path grounds safe prompts via Knowledge DB (`KB-001`..`KB-005`) before calling Mock/Ollama/OpenAI/REST adapters.
3. **Added Missing Rubric & PDF Slides**:
   - Existing Systems comparison table & Novelty/Feasibility/Publication scope
   - Team Task Distribution, RACI alignment & 4 Brainstorming Meetings
   - TikZ Gantt Chart timeline (`Sep 2026`–`Feb 2027`) + journal updates
   - GitHub/Version Control Activity (`24` commits, `e5d89a0` to `b392ac4`)
   - Verified `evaluation_report.json` (`real_test` $n=484$) and `layer2_report.json` (`splits_v2` $n=2,124$) tables + sample outputs + 45 pytest summary
   - Engineering Challenges & Solutions + complete IEEE BibTeX entries (`references.bib`)
