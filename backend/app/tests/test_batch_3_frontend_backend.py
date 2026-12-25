"""Regression tests for Batch 3 backend fixes (F-09, F-12, F-18)."""

from __future__ import annotations

import uuid

from app.config import settings
from app.core.rate_limit import InMemoryRateLimiter, _MAX_TRACKED_KEYS
from app.core.security import create_access_token, hash_password
from app.models.rule import DetectionRule
from app.models.user import User


def _create_user_headers(db_session, role: str) -> tuple[str, dict[str, str]]:
    username = f"b3_{role}_{uuid.uuid4().hex[:8]}"
    user = User(
        username=username,
        password_hash=hash_password("TempPass!123"),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(data={"sub": username, "role": role})
    return username, {"Authorization": f"Bearer {token}"}


def test_f09_rate_limiter_lru_eviction_small_cap():
    limiter = InMemoryRateLimiter(max_tracked_keys=5)
    for i in range(5):
        assert limiter.check("login", f"10.0.0.{i}", limit=10, window_seconds=60) == 0

    # Touch the oldest key so 10.0.0.1 becomes the least-recently-used entry.
    assert limiter.check("login", "10.0.0.0", limit=10, window_seconds=60) == 0

    # Insert a new IP while all entries are still active.
    assert limiter.check("login", "10.0.0.99", limit=10, window_seconds=60) == 0

    assert len(limiter._hits) == 5
    assert ("login", "10.0.0.0") in limiter._hits
    assert ("login", "10.0.0.1") not in limiter._hits
    assert ("login", "10.0.0.99") in limiter._hits


def test_f09_rate_limiter_default_cap_bounded_under_active_flood():
    limiter = InMemoryRateLimiter()
    assert _MAX_TRACKED_KEYS == 4096

    for i in range(4200):
        assert limiter.check("analyze", f"198.51.100.{i}", limit=10, window_seconds=60) == 0

    assert len(limiter._hits) == 4096
    assert ("analyze", "198.51.100.0") not in limiter._hits
    assert ("analyze", "198.51.100.4199") in limiter._hits


def test_f12_rule_patterns_visible_only_to_active_admins(client, db_session, auth_headers):
    rule = db_session.query(DetectionRule).order_by(DetectionRule.id.asc()).first()
    assert rule is not None
    assert rule.pattern

    # Anonymous requests hide patterns on list and detail endpoints.
    anon_list = client.get("/api/rules")
    assert anon_list.status_code == 200
    anon_items = anon_list.json()["data"]
    assert len(anon_items) > 0
    assert all(item["pattern"] is None for item in anon_items)

    anon_detail = client.get(f"/api/rules/{rule.id}")
    assert anon_detail.status_code == 200
    assert anon_detail.json()["data"]["pattern"] is None

    # Non-admin authenticated users also have patterns redacted.
    created_usernames = []
    try:
        for role in ("viewer", "analyst"):
            username, headers = _create_user_headers(db_session, role)
            created_usernames.append(username)

            role_list = client.get("/api/rules", headers=headers)
            assert role_list.status_code == 200
            assert all(item["pattern"] is None for item in role_list.json()["data"])

            role_detail = client.get(f"/api/rules/{rule.id}", headers=headers)
            assert role_detail.status_code == 200
            assert role_detail.json()["data"]["pattern"] is None

        # Active admin receives real regex patterns.
        admin_list = client.get("/api/rules", headers=auth_headers)
        assert admin_list.status_code == 200
        assert all(isinstance(item["pattern"], str) and item["pattern"] for item in admin_list.json()["data"])

        admin_detail = client.get(f"/api/rules/{rule.id}", headers=auth_headers)
        assert admin_detail.status_code == 200
        assert admin_detail.json()["data"]["pattern"] == rule.pattern
    finally:
        if created_usernames:
            db_session.query(User).filter(User.username.in_(created_usernames)).delete(synchronize_session=False)
            db_session.commit()


def test_f13_rule_search_filters_by_code_or_name(client):
    all_rules = client.get("/api/rules").json()["data"]
    assert len(all_rules) > 0

    by_code = client.get("/api/rules", params={"search": "RULE-DEX-003"})
    assert by_code.status_code == 200
    code_items = by_code.json()["data"]
    assert len(code_items) == 1
    assert code_items[0]["rule_code"] == "RULE-DEX-003"
    assert code_items[0]["pattern"] is None

    none_match = client.get("/api/rules", params={"search": "ZZZZ_NO_MATCH_999"})
    assert none_match.status_code == 200
    assert none_match.json()["data"] == []


def test_f18_health_components_exposes_non_secret_display_settings(client):
    resp = client.get("/api/health/components")
    assert resp.status_code == 200
    payload = resp.json()
    display = payload["components"]["display_settings"]

    assert display["default_ml_threshold"] == settings.DEFAULT_ML_THRESHOLD
    assert display["review_threshold"] == settings.REVIEW_THRESHOLD
    assert display["rule_block_threshold"] == settings.RULE_BLOCK_THRESHOLD
    assert display["transformer_block_threshold"] == settings.TRANSFORMER_BLOCK_THRESHOLD
    assert display["transformer_review_threshold"] == settings.TRANSFORMER_REVIEW_THRESHOLD
    assert display["binary_model_backend"] == settings.BINARY_MODEL_BACKEND
    assert display["binary_model_variant"] == settings.BINARY_MODEL_VARIANT
    assert display["llm_provider"] == settings.LLM_PROVIDER
    assert display["max_prompt_length"] == settings.MAX_PROMPT_LENGTH
    assert display["session_noise_floor"] == settings.SESSION_NOISE_FLOOR
    assert display["rate_limit_enabled"] == settings.RATE_LIMIT_ENABLED
    assert display["rate_limit_login_max"] == settings.RATE_LIMIT_LOGIN_MAX

    lower_keys = {k.lower() for k in display.keys()}
    forbidden = {
        "jwt_secret_key",
        "openai_api_key",
        "admin_password",
        "database_url",
        "rest_llm_url",
        "rest_llm_api_key",
        "secret",
        "password",
        "token",
    }
    assert lower_keys.isdisjoint(forbidden)
    for k in lower_keys:
        assert "secret" not in k
        assert "password" not in k
        assert "api_key" not in k
