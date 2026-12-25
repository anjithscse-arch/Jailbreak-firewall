<!-- PART2b.md (part 2/2) -->

| Demo Step 3: `Average Latency (~12ms)` vs Step 21: `~10.7 ms without LIME / ~943 ms with LIME` | Step 21 matches `backend/reports/evaluation_report.json` (`real_test`, `n=484`, `variant_b`, `T=0.70`), though live single-request latency observed in Part 6 was `85.85 ms` (attack, w/ LIME) and `127.94 ms` (benign, w/ LIME + 50 ms mock LLM sleep). | Mixed / stale |
| Section 12 benchmark table (`evaluation_report.json`, `real_test.csv`, `n=484`) | Exact numbers match `backend/reports/evaluation_report.json` (dated `2026-12-10`, commit `86c988c`). Does **not** mention newer `layer2_report.json` (`splits_v2`) or `module12_eval.md` (`splits_v3`). | Accurate for v1 report, omits v2/v3 |
| Mermaid diagram: `Block if L1 is_blocking OR p_attack >= 0.70`, `ALLOW if p_attack < 0.50` | Matches `app/services/decision.py` defaults, though omits the `REVIEW` branch (`0.50 <= p_attack < 0.70`) and multi-turn `session_risk` escalation. | Incomplete |
| Default admin note: `see ADMIN_PASSWORD in your .env` | Local `.env` has `ADMIN_PASSWORD` **missing** (and `ADMIN_USERNAME` missing). | Mismatch with local `.env` |

