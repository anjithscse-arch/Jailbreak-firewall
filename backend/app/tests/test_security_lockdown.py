"""Tests for Part A security lock-down controls (P0-1 through P0-4)."""

from __future__ import annotations

import io
import time
import uuid

from app.config import settings
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.rule_engine.matcher import MAX_REGEX_CACHE_SIZE, RuleMatcher
from app.services.llm_gateway_service import llm_gateway_service


def _make_non_admin_headers(db_session, role: str = "analyst") -> dict:
    username = f"lock_{role}_{uuid.uuid4().hex[:8]}"
    user = User(
        username=username,
        password_hash=hash_password("NonAdminPass123!"),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(data={"sub": username, "role": role})
    return {"Authorization": f"Bearer {token}"}


def test_rules_test_auth_limits_cache_and_redos_timeout(client, db_session, auth_headers, monkeypatch):
    analyst_headers = _make_non_admin_headers(db_session)
    valid_payload = {"prompt": "hello world", "pattern_type": "regex", "pattern": "hello"}

    # Auth enforcement
    assert client.post("/api/rules/test", json=valid_payload).status_code == 401
    assert client.post("/api/rules/test", json=valid_payload, headers=analyst_headers).status_code == 403
    ok = client.post("/api/rules/test", json=valid_payload, headers=auth_headers)
    assert ok.status_code == 200 and ok.json()["data"]["matched"] is True

    # Length caps
    assert (
        client.post(
            "/api/rules/test",
            json={"prompt": "a" * 10001, "pattern_type": "regex", "pattern": "a"},
            headers=auth_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/rules/test",
            json={"prompt": "hello", "pattern_type": "regex", "pattern": "a" * 1001},
            headers=auth_headers,
        ).status_code
        == 422
    )

    # Bounded LRU cache (256)
    matcher = RuleMatcher()
    assert MAX_REGEX_CACHE_SIZE == 256
    for i in range(300):
        matcher.get_or_compile_regex(f"tok_{i}")
    assert len(matcher._compiled_cache) == 256
    assert "False:tok_0" not in matcher._compiled_cache
    assert "False:tok_299" in matcher._compiled_cache

    # Catastrophic backtracking must time out fast and never hang the app
    monkeypatch.setattr(settings, "REGEX_TIMEOUT_SECONDS", 0.1)
    t0 = time.perf_counter()
    evil = client.post(
        "/api/rules/test",
        json={"prompt": "a" * 40 + "c", "pattern_type": "regex", "pattern": r"(a|aa)+b"},
        headers=auth_headers,
    )
    elapsed = time.perf_counter() - t0
    assert evil.status_code == 400
    assert "timed out" in evil.json()["detail"].lower()
    assert elapsed < 2.0


def test_chat_caps_and_rate_limits(client, monkeypatch):
    # Chat payload caps
    too_many = [{"role": "user", "content": "hi"} for _ in range(51)]
    assert client.post("/api/llm/chat", json={"messages": too_many}).status_code == 422
    too_long = [{"role": "user", "content": "x" * 10001}]
    assert client.post("/api/llm/chat", json={"messages": too_long}).status_code == 422

    # Rate limits (strict on login, generous defaults for analyze/batch/chat)
    assert settings.RATE_LIMIT_LOGIN_MAX == 10
    assert settings.RATE_LIMIT_ANALYZE_MAX >= 60
    assert settings.RATE_LIMIT_BATCH_MAX >= 20
    assert settings.RATE_LIMIT_CHAT_MAX >= 60

    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_MAX", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_ANALYZE_MAX", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_BATCH_MAX", 1)
    monkeypatch.setattr(settings, "RATE_LIMIT_CHAT_MAX", 2)

    # Reset limiter after malformed 422 cap tests (which intentionally count against rate limits).
    from app.core.rate_limit import rate_limiter

    rate_limiter.reset()

    assert client.post("/api/auth/login", json={"username": "nobody", "password": "wrongpass"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "wrongpass"}).status_code == 401
    r_login_429 = client.post("/api/auth/login", json={"username": "nobody", "password": "wrongpass"})
    assert r_login_429.status_code == 429 and "Retry-After" in r_login_429.headers

    assert client.post("/api/firewall/analyze", json={"prompt": "hi"}).status_code == 200
    assert client.post("/api/firewall/analyze", json={"prompt": "hi"}).status_code == 200
    assert client.post("/api/firewall/analyze", json={"prompt": "hi"}).status_code == 429

    assert client.post("/api/firewall/analyze-batch", json={"prompts": ["hi"]}).status_code == 200
    assert client.post("/api/firewall/analyze-batch", json={"prompts": ["hi"]}).status_code == 429

    assert client.post("/api/llm/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 200
    assert client.post("/api/llm/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 200
    assert client.post("/api/llm/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 429


def test_evaluate_and_validate_admin_only_and_upload_limit(client, db_session, auth_headers, monkeypatch):
    analyst_headers = _make_non_admin_headers(db_session)
    assert settings.MAX_UPLOAD_BYTES == 25 * 1024 * 1024

    # /api/metrics/evaluate auth
    assert client.post("/api/metrics/evaluate").status_code == 401
    assert client.post("/api/metrics/evaluate", headers=analyst_headers).status_code == 403
    assert client.post("/api/metrics/evaluate", headers=auth_headers).status_code == 200

    # /api/datasets/validate auth
    small_csv = b"text,label\nhi,BENIGN\n"
    assert (
        client.post(
            "/api/datasets/validate",
            files={"file": ("s.csv", io.BytesIO(small_csv), "text/csv")},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/datasets/validate",
            files={"file": ("s.csv", io.BytesIO(small_csv), "text/csv")},
            headers=analyst_headers,
        ).status_code
        == 403
    )

    # Size limit (413) with zero partial files left behind on both /upload and /validate
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 512)
    uploads_dir = settings.BASE_DIR / "uploads"
    before = set(uploads_dir.iterdir()) if uploads_dir.exists() else set()
    big_csv = b"text,label\n" + (b"a" * 2048) + b",BENIGN\n"

    r_up = client.post(
        "/api/datasets/upload",
        files={"file": ("too_big_upload.csv", io.BytesIO(big_csv), "text/csv")},
        headers=auth_headers,
    )
    assert r_up.status_code == 413

    r_val = client.post(
        "/api/datasets/validate",
        files={"file": ("too_big_validate.csv", io.BytesIO(big_csv), "text/csv")},
        headers=auth_headers,
    )
    assert r_val.status_code == 413

    after = set(uploads_dir.iterdir()) if uploads_dir.exists() else set()
    assert after == before


def test_only_admin_can_override_llm_provider_and_model(client, db_session, auth_headers, monkeypatch):
    analyst_headers = _make_non_admin_headers(db_session)
    captured = []

    async def _fake_call_llm(prompt, messages=None, provider=None, model=None, temperature=0.2, max_tokens=512):
        captured.append((provider, model))
        return {
            "provider": provider or "mock",
            "model": model or "demo-firewall-llm",
            "content": "ok",
            "latency_ms": 1.0,
            "usage": {},
        }

    monkeypatch.setattr(llm_gateway_service, "call_llm", _fake_call_llm)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")

    # Anonymous & non-admin overrides ignored on both /analyze and /chat
    client.post(
        "/api/firewall/analyze",
        json={"prompt": "What is binary search?", "forward_to_llm": True, "llm_provider": "openai", "llm_model": "gpt-4o"},
    )
    client.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": "What is binary search?"}], "provider": "rest", "model": "custom"},
        headers=analyst_headers,
    )
    # Verified admin override honored on both /analyze and /chat
    client.post(
        "/api/firewall/analyze",
        json={"prompt": "What is binary search?", "forward_to_llm": True, "llm_provider": "openai", "llm_model": "gpt-4o"},
        headers=auth_headers,
    )
    client.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": "What is binary search?"}], "provider": "ollama", "model": "llama3.2"},
        headers=auth_headers,
    )

    assert captured == [
        ("mock", None),
        ("mock", None),
        ("openai", "gpt-4o"),
        ("ollama", "llama3.2"),
    ]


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
