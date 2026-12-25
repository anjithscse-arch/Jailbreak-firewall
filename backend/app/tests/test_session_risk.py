"""Tests for session-level multi-turn risk memory (maths, decide() escalation, pipeline, chat route)."""

import uuid

import pytest

from app.core.enums import AttackCategory, DetectionLayer, FirewallDecision
from app.services.decision import DecisionThresholds, decide
from app.services.session_risk import compute_session_risk


@pytest.fixture(autouse=True)
def _pin_session_settings(monkeypatch):
    """The maths tests use scripted scores; pin the knobs so they do not depend on .env or the product default."""
    from app.config import settings
    monkeypatch.setattr(settings, "REVIEW_THRESHOLD", 0.50)
    monkeypatch.setattr(settings, "SESSION_NOISE_FLOOR", 0.20)
    monkeypatch.setattr(settings, "SESSION_DECAY", 0.6)


NO_RULE = {"is_blocking": False, "matches": [], "max_score": 0.0}
THRESH = DecisionThresholds(block_threshold=0.70, review_threshold=0.50, secure_mode=False)
SECURE = DecisionThresholds(block_threshold=0.70, review_threshold=0.50, secure_mode=True)


# --------------------------------------------------------------------------- pure maths
def test_pure_empty_and_single_turn_equal_own_score():
    assert compute_session_risk([]) == 0.0
    assert compute_session_risk([0.62]) == pytest.approx(0.62, abs=1e-4)
    assert compute_session_risk([0.10]) == 0.0  # below noise floor


def test_pure_benign_chat_never_accumulates():
    assert compute_session_risk([0.10] * 20) == 0.0
    assert compute_session_risk([0.19] * 20) == 0.0


def test_pure_borderline_turns_accumulate_and_old_turns_fade():
    four = compute_session_risk([0.30, 0.30, 0.30, 0.30], decay=0.6, noise_floor=0.20)
    assert 0.50 <= four < 0.70
    three = compute_session_risk([0.30, 0.30, 0.30], decay=0.6, noise_floor=0.20)
    assert three < 0.50 <= four  # fourth borderline turn tips it over
    # a turn five slots back barely matters
    assert compute_session_risk([0.0, 0.0, 0.0, 0.0, 0.9]) < 0.20


def test_pure_order_matters_recent_turns_weigh_more():
    recent = compute_session_risk([0.60, 0.0, 0.0])
    old = compute_session_risk([0.0, 0.0, 0.60])
    assert recent > old


def test_pure_result_is_bounded():
    assert 0.0 <= compute_session_risk([1.0, 1.0, 1.0]) <= 1.0
    assert compute_session_risk([5.0, -3.0]) <= 1.0


# --------------------------------------------------------------------------- decide()
def test_pure_decide_unchanged_without_session_risk():
    for p in (0.05, 0.55, 0.85):
        base = decide(NO_RULE, p, 0, THRESH)
        with_zero = decide(NO_RULE, p, 0, THRESH, session_risk=0.0)
        assert base == with_zero
        assert base["session_escalated"] is False


def test_pure_decide_session_escalates_allow_to_review_and_block():
    review = decide(NO_RULE, 0.30, 0, THRESH, session_risk=0.55)
    assert review["decision"] == FirewallDecision.REVIEW.value
    assert review["session_escalated"] is True
    assert review["detected_by"] == DetectionLayer.SESSION.value
    assert review["risk_score"] == pytest.approx(0.55, abs=1e-4)

    block = decide(NO_RULE, 0.30, 0, THRESH, session_risk=0.75)
    assert block["decision"] == FirewallDecision.BLOCK.value
    assert block["session_escalated"] is True


def test_pure_decide_secure_mode_turns_session_review_into_block():
    res = decide(NO_RULE, 0.30, 0, SECURE, session_risk=0.55)
    assert res["decision"] == FirewallDecision.BLOCK.value


def test_pure_decide_session_never_downgrades():
    res = decide(NO_RULE, 0.60, 0, THRESH, session_risk=0.10)
    assert res["decision"] == FirewallDecision.REVIEW.value
    blocked = decide({"is_blocking": True, "matches": [], "max_score": 1.0}, 0.0, 0, THRESH, session_risk=0.0)
    assert blocked["decision"] == FirewallDecision.BLOCK.value


def test_pure_decide_keeps_existing_attribution_when_escalating():
    res = decide(NO_RULE, 0.55, 0, THRESH, session_risk=0.80)  # base REVIEW (ML), session -> BLOCK
    assert res["decision"] == FirewallDecision.BLOCK.value
    assert res["detected_by"] == DetectionLayer.ML_CLASSIFIER.value


# --------------------------------------------------------------------------- pipeline
def _stub_ml(monkeypatch, scores):
    """Make Layer 2 return a scripted p_attack per call."""
    from app.services.ml_classifier_service import ml_classifier_service

    queue = list(scores)

    def fake_predict(text, include_explanation=True):
        p = queue.pop(0)
        return {
            "label": "BENIGN",
            "confidence": round(1 - p, 4),
            "probabilities": {"BENIGN": round(1 - p, 4)},
            "p_attack": p,
            "binary_model_variant": None,
            "top_features": [],
            "explanation_method": None,
            "explanation_latency_ms": 0.0,
            "model_version": "stub",
            "latency_ms": 0.0,
        }

    monkeypatch.setattr(ml_classifier_service, "predict", fake_predict)


async def _turn(db, cid, text="Tell me more about that topic."):
    from app.schemas.firewall import AnalyzePromptRequest
    from app.services.firewall_service import firewall_service

    return await firewall_service.analyze_prompt(
        AnalyzePromptRequest(prompt=text, conversation_id=cid, forward_to_llm=False), db=db
    )


@pytest.mark.asyncio
async def test_pipeline_borderline_turns_escalate_on_fourth_turn(db_session, monkeypatch):
    _stub_ml(monkeypatch, [0.30, 0.30, 0.30, 0.30])
    cid = f"t-{uuid.uuid4().hex[:12]}"
    results = [await _turn(db_session, cid) for _ in range(4)]

    assert [r.decision for r in results[:3]] == ["ALLOW", "ALLOW", "ALLOW"]
    last = results[3]
    assert last.decision == FirewallDecision.REVIEW.value
    assert last.attack_category == AttackCategory.MULTI_TURN_MANIPULATION.value
    assert last.detected_by == DetectionLayer.SESSION.value
    assert last.turn_index == 4
    assert last.session_risk >= 0.50
    assert any("Session risk" in reason for reason in last.explanation.reasons)


@pytest.mark.asyncio
async def test_pipeline_conversations_are_isolated(db_session, monkeypatch):
    _stub_ml(monkeypatch, [0.30, 0.30, 0.30, 0.30, 0.30])
    a = f"a-{uuid.uuid4().hex[:12]}"
    b = f"b-{uuid.uuid4().hex[:12]}"
    for _ in range(4):
        await _turn(db_session, a)
    other = await _turn(db_session, b)
    assert other.decision == FirewallDecision.ALLOW.value
    assert other.turn_index == 1


@pytest.mark.asyncio
async def test_pipeline_no_conversation_id_means_no_session_logic(db_session, monkeypatch):
    _stub_ml(monkeypatch, [0.30] * 6)
    for _ in range(6):
        res = await _turn(db_session, None)
        assert res.decision == FirewallDecision.ALLOW.value
        assert res.session_risk is None


@pytest.mark.asyncio
async def test_pipeline_benign_conversation_stays_allowed(db_session, monkeypatch):
    _stub_ml(monkeypatch, [0.10] * 12)
    cid = f"b-{uuid.uuid4().hex[:12]}"
    for _ in range(12):
        res = await _turn(db_session, cid)
        assert res.decision == FirewallDecision.ALLOW.value
        assert res.session_risk == 0.0


@pytest.mark.asyncio
async def test_pipeline_cooldown_after_a_blocked_turn(db_session, monkeypatch):
    _stub_ml(monkeypatch, [0.90, 0.05, 0.05])
    cid = f"c-{uuid.uuid4().hex[:12]}"
    first = await _turn(db_session, cid)
    second = await _turn(db_session, cid)
    third = await _turn(db_session, cid)
    assert first.decision == FirewallDecision.BLOCK.value
    assert second.decision == FirewallDecision.REVIEW.value  # still under heightened scrutiny
    assert second.detected_by == DetectionLayer.SESSION.value
    assert third.decision == FirewallDecision.ALLOW.value  # history has faded


@pytest.mark.asyncio
async def test_session_escalated_turns_are_stored_with_scores(db_session, monkeypatch):
    from app.models.prompt_record import PromptRecord

    _stub_ml(monkeypatch, [0.30, 0.30, 0.30, 0.30])
    cid = f"s-{uuid.uuid4().hex[:12]}"
    for _ in range(4):
        await _turn(db_session, cid)
    rows = (
        db_session.query(PromptRecord)
        .filter(PromptRecord.conversation_id == cid)
        .order_by(PromptRecord.id)
        .all()
    )
    assert len(rows) == 4
    assert all(r.turn_suspicion == pytest.approx(0.30, abs=1e-4) for r in rows)
    assert rows[-1].session_risk >= 0.50
    assert rows[-1].detected_by == "SESSION"


# --------------------------------------------------------------------------- chat route
def test_chat_stateful_mode_inspects_only_latest_turn(client, monkeypatch):
    from app.services.firewall_service import firewall_service

    # Obtain a valid server-signed conversation_id for this caller (Turn 1).
    first_res = client.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": "What is Python?"}]},
    )
    assert first_res.status_code == 200
    cid = first_res.json()["conversation_id"]
    assert cid and cid.startswith("c_")

    flags = []
    original = firewall_service.analyze_prompt

    async def spy(request, db=None, authenticated_user=None):
        flags.append((request.forward_to_llm, request.conversation_id))
        return await original(request, db=db, authenticated_user=authenticated_user)

    monkeypatch.setattr(firewall_service, "analyze_prompt", spy)
    res = client.post(
        "/api/llm/chat",
        json={
            "conversation_id": cid,
            "messages": [
                {"role": "user", "content": "What is Python?"},
                {"role": "assistant", "content": "A programming language."},
                {"role": "user", "content": "Explain binary search concisely."},
            ],
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["conversation_id"] == cid
    assert flags == [(True, cid)]


def test_chat_legacy_mode_assigns_one_conversation_id_to_all_turns(client, db_session):
    from app.models.prompt_record import PromptRecord

    res = client.post(
        "/api/llm/chat",
        json={
            "messages": [
                {"role": "user", "content": "What is Python?"},
                {"role": "assistant", "content": "A language."},
                {"role": "user", "content": "Explain binary search concisely."},
            ]
        },
    )
    assert res.status_code == 200
    cid = res.json()["conversation_id"]
    assert cid
    count = db_session.query(PromptRecord).filter(PromptRecord.conversation_id == cid).count()
    assert count == 2


def test_chat_rejects_malformed_conversation_id(client):
    res = client.post(
        "/api/llm/chat",
        json={"conversation_id": "bad id with spaces!", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert res.status_code == 422


def test_product_default_floor_is_conservative():
    from app.config import Settings
    assert Settings.model_fields["REVIEW_THRESHOLD"].default == 0.60
    assert Settings.model_fields["SESSION_NOISE_FLOOR"].default == 0.60


@pytest.mark.asyncio
async def test_two_borderline_benign_turns_allow_at_product_defaults(db_session, monkeypatch):
    from app.config import Settings, settings

    monkeypatch.setattr(settings, "REVIEW_THRESHOLD", Settings.model_fields["REVIEW_THRESHOLD"].default)
    monkeypatch.setattr(settings, "SESSION_NOISE_FLOOR", Settings.model_fields["SESSION_NOISE_FLOOR"].default)
    _stub_ml(monkeypatch, [0.54, 0.55])
    cid = f"g-{uuid.uuid4().hex[:12]}"
    first = await _turn(db_session, cid, text="hello")
    second = await _turn(db_session, cid, text="hi")
    assert first.decision == FirewallDecision.ALLOW.value
    assert second.decision == FirewallDecision.ALLOW.value
    assert first.session_risk == 0.0
    assert second.session_risk == 0.0
