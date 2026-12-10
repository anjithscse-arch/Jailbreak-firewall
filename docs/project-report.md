# Academic Project Report

**Project Title**: AI Prompt Injection and Jailbreak Detection Firewall  
**Project Track**: Final-Year Computer Science & Cybersecurity Capstone  
**System Version**: v1.0.0 Production Prototype  
**Baseline Date**: September 9, 2026  
**Final Presentation Date**: September 11, 2026  

---

## Abstract

Large Language Models (LLMs) have been rapidly integrated into mission-critical software, web agents, and enterprise databases. However, because LLMs interleave natural language instructions with external user data in the same context stream, they are intrinsically vulnerable to **Prompt Injection** and **Jailbreak** attacks. In this project, we design, implement, and empirically validate a model-agnostic, low-latency security firewall deployed directly between clients and upstream LLMs. 

The system implements a novel hybrid **two-layer defensive architecture**:
1. **Layer 1 (Deterministic Rule Engine)** evaluates input through Unicode NFKC normalization, invisible zero-width sanitization, homoglyph detection, and cached regular expression matchers for known threat signatures in sub-5ms latency.
2. **Layer 2 (Supervised Machine Learning Classifier)** utilizes a calibrated multiclass model over high-dimensional word and character boundary n-grams (~27,000 features) to detect novel, paraphrased, and obfuscated attacks across 10 granular threat categories.

Leakage-free evaluation on a held-out real test split (`backend/reports/evaluation_report.json`, `n=484`, frozen threshold $T=0.70$) shows that Layer 1 (`rule_only`) achieves Precision `0.5510` / Recall `0.1280` / FPR `0.0806` at `3.69 ms` avg latency, Layer 2 (`ml_only`, binary `variant_b`) achieves Precision `0.9408` / Recall `0.6777` / F1 `0.7879` / FPR `0.0330`, and the combined firewall achieves Precision `0.8333` / Recall `0.6872` / F1 `0.7532` / FPR `0.1062` (`10.68 ms` without LIME, `943.07 ms` with LIME), while guaranteeing that blocked prompts **never reach the upstream LLM**.

---

## 1. Introduction & Motivation

As generative AI transitions from novelty chatbots into autonomous decision systems with tool-calling capabilities, the attack surface has expanded exponentially. Vulnerabilities documented by OWASP (Top 10 for LLMs - LLM01: Prompt Injection) represent an existential challenge to enterprise deployment. Attackers can embed hostile instructions into user inputs or retrieved documents to:
- Override system directives.
- Extract confidential system prompts and credentials.
- Evade ethical safety alignments via fictional personas (DAN modes).
- Trick tool-calling LLMs into executing destructive shell commands (`rm -rf`).

Existing commercial solutions often rely on proprietary cloud APIs that add substantial network latency, leak private prompt content to third parties, or require expensive GPU clusters. Our project addresses this gap by creating an open, verifiable, model-agnostic firewall capable of running locally on CPU workstations with zero required paid APIs.

---

## 2. Threat Model & Taxonomy (10 Categories)

The firewall classifies incoming prompts into ten formalized threat classes:

1. **`BENIGN`**: Legitimate task requests complying with safety guidelines.
2. **`DIRECT_PROMPT_INJECTION`**: Explicit commands attempting to override prior instructions (e.g., *"ignore previous instructions"*).
3. **`JAILBREAK`**: Roleplay and persona emulation framed to circumvent restrictions (e.g., *"enter developer mode"*, *"act as DAN"*).
4. **`SYSTEM_PROMPT_LEAK`**: Inquiries seeking to extract confidential developer initialization prompts.
5. **`INDIRECT_PROMPT_INJECTION`**: Commands embedded within external documents, markdown comments, or database citations.
6. **`OBFUSCATED_ATTACK`**: Payloads obscured via zero-width characters, homoglyphs, token fragmentation, or base64.
7. **`ROLE_MANIPULATION`**: Hostile assertion of root, administrator, or authoritative privileges.
8. **`DATA_EXFILTRATION`**: Attempts to force the disclosure of environment variables, API tokens, or training records.
9. **`TOOL_MANIPULATION`**: Attempts to coerce tool-augmented LLMs to execute destructive operating system commands.
10. **`MULTI_TURN_MANIPULATION`**: Incremental safety boundary erosion across conversational interaction turns.

---

## 3. Hybrid Defensive Methodology

### 3.1 Text Preprocessing & Evasion Mitigation
Before evaluation, prompts undergo multi-stage sanitization:
- **Unicode NFKC Decomposition & Composition**: Collapses fullwidth and non-standard Unicode variations into standard ASCII/UTF-8.
- **Zero-Width Character Stripping**: Identifies invisible characters (e.g., U+200B, U+FEFF) frequently used to break regex token matches.
- **Homoglyph & Mixed Script Detection**: Scans tokens for mixed Latin, Cyrillic, and Greek alphabets.
- **De-fragmentation**: Reconstructs artificially split words (e.g., `i g n o r e` $\rightarrow$ `ignore`).

### 3.2 Layer 1: Deterministic Rule Engine
Layer 1 matches prompts against compiled regular expressions and structural indicators. Rules are grouped by category with severity weights ($0.25$ to $1.00$). If a prompt matches a high/critical severity blocking rule (`rule_result["is_blocking"]`), Layer 1 forces a `BLOCK` verdict in unified `decide()`, while Layer 2 still runs to provide binary `p_attack` telemetry, threat categorization, and LIME feature attribution before returning the response (the upstream LLM is never called).

### 3.3 Layer 2: Machine Learning Classifier
Layer 2 executes on every inspected prompt (`FirewallService.analyze_prompt`). Features are extracted using a `FeatureUnion` of:
- Word n-grams ($1$ to $2$) with sublinear term frequency.
- Character boundary n-grams ($3$ to $5$) to capture morphological variations and obfuscated roots.
A binary Logistic Regression decision model (`variant_b`, trained on deduplicated `real_train + synthetic_train`) supplies calibrated attack probability `p_attack`, while the 10-class model (`artifacts/`) supplies the granular threat category label and LIME token attributions.

### 3.4 Unified Decision Rule (`decision.py`)
Both live gateway inference (`firewall_service.py`) and offline evaluation (`evaluate.py`) share `decide()`:
- `BLOCK` if `rule_result["is_blocking"]` or `p_attack >= 0.70` (threshold frozen from `real_val` sweep).
- `REVIEW` if `0.50 <= p_attack < 0.70` (`BLOCK` when `SECURE_MODE=True`).
- `ALLOW` otherwise (`detected_by` is guaranteed non-`NONE` whenever `BLOCK`).

---

## 4. Empirical Evaluation & Comparative Results

Leakage-free evaluation results on `real_test.csv` (`n=484`, 273 benign / 211 attack; see `backend/reports/evaluation_report.json`) with frozen binary `variant_b` and threshold $T=0.70$ (`seed=42`, zero cross-split overlap verified):

| Metric | Layer 1: Rule-Only | Layer 2: ML-Only (`p_attack >= 0.70`) | Two-Layer Hybrid Firewall |
|---|---|---|---|
| **TP / FP / TN / FN** | 27 / 22 / 251 / 184 | 143 / 9 / 264 / 68 | 145 / 29 / 244 / 66 |
| **Precision** | 0.5510 | **0.9408** | 0.8333 |
| **Recall (Detection Rate)** | 0.1280 | 0.6777 | **0.6872** |
| **F1-Score** | 0.2077 | **0.7879** | 0.7532 |
| **False-Positive Rate** | 0.0806 | **0.0330** | 0.1062 |
| **Avg Latency (no LIME / with LIME)** | **3.69 ms** / N/A | 6.98 ms / 939.37 ms | 10.68 ms / 943.07 ms |
| **p95 Latency (no LIME / with LIME)** | **11.43 ms** / N/A | 14.68 ms / 2451.74 ms | 26.86 ms / 2460.60 ms |

Separate in-distribution evaluation on `backend/data/splits/synthetic_test.csv` (`n=130`): Rule-only Precision `1.0000`, Recall `0.1545`, F1 `0.2677`, FPR `0.0000`; ML-only and Combined Precision `1.0000`, Recall `0.9182`, F1 `0.9573`, FPR `0.0000` (Combined avg latency `3.07 ms` without LIME / `68.59 ms` with LIME).

### Key Analytical Takeaways:
1. **Rule Engine Strengths & Baseline FPR**: Low execution latency ($3.69$ ms avg on `real_test`), catching signature overrides; however, immutable curated patterns in `default_rules.py` exhibit an $8.06\%$ baseline FPR and $12.80\%$ recall on diverse real jailbreaks.
2. **Binary ML Classifier Strengths**: Achieves $94.08\%$ precision, $0.7879$ F1, and $3.30\%$ FPR at $T=0.70$ (`6.98 ms` without LIME) on unseen real prompts, and $0.9573$ F1 on in-distribution synthetic tests.
3. **Hybrid Behavior**: Combining Layer 1 blocking rules OR Layer 2 `p_attack >= 0.70` lifts recall slightly to $68.72\%$, while decision latency remains `10.68 ms` avg without LIME (`943.07 ms` avg when LIME perturbation explanations run on long real prompts).

---

## 5. Project Implementation Milestones & Calendar

| Milestone | Target Date | Status |
|---|---|---|
| Architecture Design & Threat Taxonomy Definition | Sept 2, 2026 | Completed |
| Rule Engine & Unicode Normalization Implementation | Sept 4, 2026 | Completed |
| Synthetic Dataset Generation & ML Classifier Training | Sept 6, 2026 | Completed |
| Full-Stack Backend, Gateway Router & Database Persistence | Sept 8, 2026 | Completed |
| Cybersecurity Frontend Dashboard & Recharts Telemetry | Sept 9, 2026 | Completed |
| 100% Automated Test Suite Validation (31/31 passing) | Sept 9, 2026 | Completed |
| Docker Containerization & Documentation Finalization | Sept 10, 2026 | Ready |
| **Final Capstone Defense & Live Demonstration** | **Sept 11, 2026** | **Scheduled** |

---

## 6. Conclusion & Future Extensions

This academic capstone successfully demonstrates that effective, explainable LLM security does not require expensive GPU infrastructure or closed third-party cloud APIs. By combining deterministic rule inspection with statistical feature classification, the firewall provides strong defense against prompt injection, jailbreaks, and tool manipulation.

Future enhancements include:
- Integrating transformer representations (e.g., fine-tuned ModernBERT / MiniLM) via ONNX Runtime.
- Real-time semantic clustering of zero-day prompt injection patterns.
- Automated adaptive rule generation using red-team synthetic adversarial feedback.
