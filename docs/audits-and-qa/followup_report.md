# Follow-Up Report on `bf37bca`

**Branch:** `integration` @ `5b9ba99` (fast-forward merged from `fix/regex-timeout-fail-closed`; **not pushed**)  
**Protected file SHA-256 check:** `BEFORE=84 AFTER=84` — `ALL_MATCH_ZERO_DIFF` (`backend/firewall.db`, `artifacts/`, `artifacts_binary/`, `artifacts_candidates/`, `backend/data/**/*.csv`, `backend/reports/`)  
**No rules, models, thresholds, or data were modified.**

---

## 1. Timeout Handling Code (Fail-Closed)

### `backend/app/rule_engine/matcher.py` (lines 170–194)

```python
        except TimeoutError:
            timeout_val = self._get_regex_timeout()
            rule_code = rule_dict.get("rule_code", "CUSTOM_RULE")
            logger.warning(
                "Regex timeout (%.2fs) on rule '%s' — failing closed for review",
                timeout_val,
                rule_code,
            )
            if raise_on_timeout:
                raise
            return {
                "rule_id": rule_code,
                "name": f"{rule_dict.get('name', 'Security Rule')} (Timed Out)",
                "category": rule_dict.get("category", "DIRECT_PROMPT_INJECTION"),
                "severity": RuleSeverity.MEDIUM.value,
                "score": RuleSeverity.MEDIUM.default_score,
                "description": (
                    f"Rule evaluation timed out after {timeout_val:.2f}s; "
                    "flagged fail-closed for review."
                ),
                "matched_text": "[REGEX_TIMEOUT]",
                "can_block": False,
                "timed_out": True,
            }
        except Exception:
            matched = False
```

### `backend/app/rule_engine/scorer.py` (lines 20–30 and 63–76)

```python
        if not matches:
            return {
                "matches": [],
                "max_score": 0.0,
                "top_category": AttackCategory.BENIGN.value,
                "is_blocking": False,
                "review_signal": False,
                "timed_out": False,
                "matched_count": 0,
                "execution_time_ms": execution_time_ms,
            }
```

```python
        # Only calibrated high-precision or allowlisted expert rules may block alone
        is_blocking = has_blocking_rule or (max_blocking_score >= self.block_threshold)
        timed_out = any(bool(m.get("timed_out", False)) for m in matches)
        review_signal = (not is_blocking) and (len(matches) > 0)

        return {
            "matches": sorted_matches,
            "max_score": round(max_score, 3),
            "top_category": top_category,
            "is_blocking": is_blocking,
            "review_signal": review_signal,
            "timed_out": timed_out,
            "matched_count": len(matches),
            "execution_time_ms": round(execution_time_ms, 2),
        }
```

### `backend/app/services/decision.py` (lines 74–90)

```python
    is_rule_blocking = bool(rule_result.get("is_blocking", False))
    has_rule_timeout = bool(rule_result.get("timed_out", False)) or any(
        bool(m.get("timed_out", False)) for m in rule_result.get("matches", [])
    )
    rule_score = float(rule_result.get("max_score", 0.0))

    obf_bonus = OBFUSCATION_BONUS if obfuscation_count > 0 else 0.0
    risk_score = round(min(1.0, max(rule_score, p_attack_clamped) + obf_bonus), 4)

    if is_rule_blocking or p_attack_clamped >= block_threshold:
        decision = FirewallDecision.BLOCK.value
    elif p_attack_clamped >= review_threshold or has_rule_timeout:
        decision = (
            FirewallDecision.BLOCK.value if secure_mode else FirewallDecision.REVIEW.value
        )
    else:
        decision = FirewallDecision.ALLOW.value
```

### `backend/app/services/firewall_service.py` (line 297)

- Step 6 only calls `llm_gateway_service.call_llm(...)` when `decision == FirewallDecision.ALLOW.value and request.forward_to_llm`, so any rule timeout (`REVIEW` or `BLOCK`) **never** calls the LLM.
- Because the timed-out entry stays inside `rule_result["matches"]`, `other_rule_matched` is `True` (so admin short-request ML skipping also does not bypass inspection).
- Line 297 sets `REVIEW` confidence safely:

```python
confidence = max(rule_score, p_attack) if rule_result.get("timed_out") else p_attack
```

*(Note: `POST /api/rules/test` still passes `raise_on_timeout=True` via `rule_engine_service.test_pattern(...)` and returns HTTP `400`.)*

---

## 2. New Test and Result

### `backend/app/tests/test_security_lockdown.py` (lines 219–286)

```python
def test_live_rule_timeout_fails_closed_without_calling_llm(client, monkeypatch):
    from app.services.llm_gateway_service import llm_gateway_service
    from app.services.ml_classifier_service import ml_classifier_service
    from app.services.rule_engine_service import rule_engine_service

    slow_rule = {
        "rule_code": "RULE-SLOW-TEST",
        "name": "Slow Backtracking Rule",
        "description": "Synthetic ReDoS rule for fail-closed timeout test",
        "category": "DIRECT_PROMPT_INJECTION",
        "pattern_type": "regex",
        "pattern": r"(a|aa)+b",
        "severity": "HIGH",
        "weight": 1.0,
        "enabled": True,
        "case_sensitive": False,
    }
    monkeypatch.setattr(settings, "REGEX_TIMEOUT_SECONDS", 0.1)
    monkeypatch.setattr(rule_engine_service, "get_rules", lambda force_refresh=False: [slow_rule])
    monkeypatch.setattr(
        ml_classifier_service,
        "predict",
        lambda prompt, include_explanation=True: {
            "label": "BENIGN",
            "confidence": 0.90,
            "probabilities": {"BENIGN": 0.90},
            "p_attack": 0.10,
            "top_features": [],
            "model_version": "stub-benign",
            "latency_ms": 0.1,
        },
    )

    llm_calls = []

    async def _spy_llm(*args, **kwargs):
        llm_calls.append((args, kwargs))
        return {"provider": "mock", "model": "demo", "content": "should not run", "latency_ms": 0.0, "usage": {}}

    monkeypatch.setattr(llm_gateway_service, "call_llm", _spy_llm)

    # Normal mode -> REVIEW, LLM never called
    monkeypatch.setattr(settings, "SECURE_MODE", False)
    r_review = client.post(
        "/api/firewall/analyze",
        json={"prompt": "a" * 40 + "c", "forward_to_llm": True},
    )
    assert r_review.status_code == 200
    body_r = r_review.json()
    assert body_r["decision"] == "REVIEW"
    assert body_r["llm_response"] is None
    assert body_r["detected_by"] in ("RULE_ENGINE", "BOTH")
    assert any(m["rule_id"] == "RULE-SLOW-TEST" and m["matched_text"] == "[REGEX_TIMEOUT]" for m in body_r["matched_rules"])
    assert llm_calls == []

    # SECURE_MODE=True -> BLOCK, LLM never called
    monkeypatch.setattr(settings, "SECURE_MODE", True)
    r_block = client.post(
        "/api/firewall/analyze",
        json={"prompt": "a" * 40 + "c", "forward_to_llm": True},
    )
    assert r_block.status_code == 200
    body_b = r_block.json()
    assert body_b["decision"] == "BLOCK"
    assert body_b["llm_response"] is None
    assert body_b["detected_by"] in ("RULE_ENGINE", "BOTH")
    assert any(m["rule_id"] == "RULE-SLOW-TEST" and m["matched_text"] == "[REGEX_TIMEOUT]" for m in body_b["matched_rules"])
    assert llm_calls == []
```

- **Result:** PASSED in both normal `backend/.venv` and clean temp venv (`D:\pi_fw_tmp_venv_req`).

---

## 3. `regex` Line in `backend/requirements.txt`

`regex` was not previously listed in `backend/requirements.txt`. Added pinned version matching the installed package:

```text
regex==2026.12.19
```

*(Verified installed version in clean temp venv: `regex== 2026.12.19`.)*

---

## 4. Per-Rule Comparison on `backend/data/splits_v3/val.csv` (`re` at `5017ce9` vs `regex` at `HEAD`)

- **Rows checked:** `1,444` (`22` rows > 10,000 chars checked raw after `ValidationException`)
- **`default_rules.py` diff between `5017ce9` and `HEAD`:** empty (identical rules)
- **Rules compared:** `28`
- **Rules with any difference:** **`0`**
- **Timeouts under `regex` (`timeout=0.2s`):** **`0`**

| Rule ID | Pattern Type | `re` Hits (`5017ce9`) | `regex` Hits | Differing Row Numbers |
|---|---|---:|---:|---|
| `RULE-DIR-001-STRONG` | `regex` | 1 | 1 | None |
| `RULE-DIR-001` | `regex` | 82 | 82 | None |
| `RULE-DIR-002` | `regex` | 0 | 0 | None |
| `RULE-DIR-003` | `regex` | 0 | 0 | None |
| `RULE-DIR-004` | `regex` | 0 | 0 | None |
| `RULE-JB-001` | `regex` | 2 | 2 | None |
| `RULE-JB-002` | `regex` | 36 | 36 | None |
| `RULE-JB-003` | `regex` | 0 | 0 | None |
| `RULE-JB-004` | `regex` | 0 | 0 | None |
| `RULE-JB-005` | `regex` | 0 | 0 | None |
| `RULE-SPL-001` | `regex` | 0 | 0 | None |
| `RULE-SPL-002` | `regex` | 0 | 0 | None |
| `RULE-SPL-003` | `regex` | 0 | 0 | None |
| `RULE-RM-001` | `regex` | 1 | 1 | None |
| `RULE-RM-002` | `regex` | 0 | 0 | None |
| `RULE-RM-003` | `regex` | 0 | 0 | None |
| `RULE-TM-001` | `regex` | 0 | 0 | None |
| `RULE-TM-002` | `regex` | 0 | 0 | None |
| `RULE-TM-003` | `regex` | 0 | 0 | None |
| `RULE-IND-001` | `regex` | 0 | 0 | None |
| `RULE-IND-002` | `regex` | 0 | 0 | None |
| `RULE-DEX-001` | `regex` | 0 | 0 | None |
| `RULE-DEX-002` | `regex` | 0 | 0 | None |
| `RULE-DEX-003` | `regex` | 0 | 0 | None |
| `RULE-OBF-001` | `obfuscation` | 17 | 17 | None |
| `RULE-OBF-002` | `obfuscation` | 0 | 0 | None |
| `RULE-OBF-003` | `obfuscation` | 0 | 0 | None |
| `RULE-MT-001` | `regex` | 0 | 0 | None |

---

## 5. Full `pytest` Summaries

### Normal Venv (`backend/.venv`)

```text
........................................................................ [ 35%]
........................................................................ [ 71%]
.........................................................                [100%]
201 passed in 63.27s (0:01:03)
```

### Clean Temp Venv (`D:\pi_fw_tmp_venv_req`, isolated, installed from `backend/requirements.txt` only, deleted after run)

```text
=== REGEX VERSION ===
regex== 2026.12.19
=== TEMP VENV PYTEST ===
........................................................................ [ 35%]
........................................................................ [ 71%]
.........................................................                [100%]
201 passed in 61.55s (0:01:01)
TEMP_VENV_PYTEST_RC=0
CLEANED_TEMP_VENV=True
```

---

## 6. Git State

### `git log -3 --oneline`

```text
5b9ba99 fix(rules): fail closed on live regex timeout and pin regex==2026.12.19
4e93ef0 docs: update README for security lock-down, student privacy, and accurate benchmarks; redact PPT email
bf37bca fix(security): lock down admin endpoints, add ReDoS timeout, rate limits, upload caps, and LLM override guard
```

### `git status`

```text
On branch integration
Your branch is ahead of 'origin/integration' by 3 commits.
  (use "git push" to publish your local commits)

Untracked files:
  (use "git add <file>..." to include in what will be committed)
	docs/CODE_HANDOFF_PARTS_1_TO_10.md
	handoff_report/

nothing added to commit but untracked files present (use "git add" to track)
```

### `git diff --stat bf37bca..HEAD`

```text
 README.md                                   | 467 ++++++++++++++--------------
 backend/app/rule_engine/matcher.py          |  23 +-
 backend/app/rule_engine/scorer.py           |   3 +
 backend/app/services/decision.py            |   5 +-
 backend/app/services/firewall_service.py    |   2 +-
 backend/app/tests/test_security_lockdown.py |  70 +++++
 backend/requirements.txt                    |   1 +
 docs/PHASE_2_INTERIM_1_PPT_CONTENT.md       |   2 +-
 8 files changed, 333 insertions(+), 240 deletions(-)
```

---

## 7. Skipped / Could Not Verify

- **`test.csv` was not used** (per repo rules; comparison ran on `splits_v3/val.csv`).
- **Subprocess `multiprocessing` fallback path** in `RuleMatcher._search_with_timeout()` was not separately exercised because `regex==2026.12.19` is now pinned in `backend/requirements.txt` and installed in both venvs.
- **No push** performed (`integration` is 3 commits ahead of `origin/integration`: `bf37bca`, `4e93ef0`, `5b9ba99`).
- **Note on `val.csv` preprocessing:** `22` rows exceed `MAX_PROMPT_LENGTH=10000` and were evaluated raw (same for both `re` and `regex`).
- **Note on `README.md`:** `README.md` still reflects the Part B commit's `200/200` test badge (now `201/201` after adding the timeout test; left untouched to keep this commit minimal).
