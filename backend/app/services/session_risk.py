"""Session-level (multi-turn) risk memory.

Each user turn gets a *suspicion* score (its Layer 2 attack probability, or the rule score when a
calibrated blocking rule fired).  The scores of the last few turns of a conversation are combined
with a decayed noisy-OR so that several individually-borderline turns can add up to a verdict,
while old turns fade out and ordinary benign chat never accumulates.

    session_risk = 1 - prod_k (1 - decay**k * c_k)          (k = 0 is the current turn)
    c_k          = s_k if s_k >= noise_floor else 0

With a single turn this equals that turn's own suspicion, so single-turn behaviour is unchanged.
"""

import hashlib
import hmac
import re
import secrets
from typing import Any, List, Mapping, Optional, Sequence, Tuple

from app.config import settings

ANON_SESSION_COOKIE = "fw_anon_sid"
_CONV_ID_RE = re.compile(r"^c_([0-9a-f]{24})_([0-9a-f]{24})$")
_ANON_SID_RE = re.compile(r"^[0-9a-f]{16,64}$")
_UNSET_USER_ID: Any = object()


def _sign_conversation_nonce(owner_key: str, nonce: str) -> str:
    msg = f"pi_fw_conv_v1:{owner_key}:{nonce}".encode("utf-8")
    digest = hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return digest[:24]


def issue_conversation_id(owner_key: str) -> str:
    """Mint an unguessable, HMAC-bound conversation ID (51 chars, matches [A-Za-z0-9_-]+)."""
    nonce = secrets.token_hex(12)
    sig = _sign_conversation_nonce(owner_key, nonce)
    return f"c_{nonce}_{sig}"


def verify_conversation_id(conversation_id: Optional[str], owner_key: str) -> bool:
    """Return True iff conversation_id was issued by this server for owner_key."""
    if not conversation_id or not isinstance(conversation_id, str):
        return False
    m = _CONV_ID_RE.match(conversation_id)
    if not m:
        return False
    nonce, sig = m.group(1), m.group(2)
    expected = _sign_conversation_nonce(owner_key, nonce)
    return hmac.compare_digest(sig, expected)


def resolve_http_conversation_id(
    requested_cid: Optional[str],
    verified_username: Optional[str],
    existing_anon_sid: Optional[str],
    mint_if_missing: bool,
) -> Tuple[Optional[str], Optional[str]]:
    """Resolve a caller-isolated conversation ID for HTTP routes without schema changes.

    Returns ``(effective_conversation_id, new_anon_sid_cookie_to_set)``.
    Unsigned, tampered, or cross-user conversation IDs are never reused; a fresh
    HMAC-bound ID is minted instead.
    """
    if verified_username:
        owner_key = f"user:{verified_username}"
        if requested_cid and verify_conversation_id(requested_cid, owner_key):
            return requested_cid, None
        if requested_cid is None and not mint_if_missing:
            return None, None
        return issue_conversation_id(owner_key), None

    if requested_cid is None and not mint_if_missing:
        return None, None

    valid_existing = (
        existing_anon_sid
        if (existing_anon_sid and _ANON_SID_RE.match(existing_anon_sid))
        else None
    )
    anon_sid = valid_existing or secrets.token_hex(16)
    new_cookie = None if valid_existing is not None else anon_sid
    owner_key = f"anon:{anon_sid}"

    if requested_cid and valid_existing is not None and verify_conversation_id(requested_cid, owner_key):
        return requested_cid, None
    return issue_conversation_id(owner_key), new_cookie


def turn_suspicion(p_attack: float, rule_result: Mapping[str, Any]) -> float:
    """Per-turn suspicion: attack probability, raised to the rule score only for blocking rules."""
    score = float(p_attack)
    if rule_result.get("is_blocking"):
        score = max(score, float(rule_result.get("max_score", 0.0)))
    return min(1.0, max(0.0, score))


def compute_session_risk(
    scores_newest_first: Sequence[float],
    decay: Optional[float] = None,
    noise_floor: Optional[float] = None,
) -> float:
    """Combine per-turn suspicion scores (current turn first) into one session risk in [0, 1]."""
    decay = settings.SESSION_DECAY if decay is None else decay
    noise_floor = settings.SESSION_NOISE_FLOOR if noise_floor is None else noise_floor

    survive = 1.0
    weight = 1.0
    for raw in scores_newest_first:
        score = min(1.0, max(0.0, float(raw)))
        contribution = score if score >= noise_floor else 0.0
        survive *= 1.0 - weight * contribution
        weight *= decay
    return round(1.0 - survive, 4)


def load_prior_scores(
    db,
    conversation_id: str,
    window: Optional[int] = None,
    user_id: Any = _UNSET_USER_ID,
) -> List[float]:
    """Return stored suspicion scores of earlier turns in this conversation, newest first.

    When ``user_id`` is passed (including ``None`` for anonymous callers), prior history
    is strictly scoped to that owner so one user can never affect another's risk.
    """
    from app.models.prompt_record import PromptRecord  # local import keeps the maths importable alone

    limit = settings.SESSION_WINDOW_TURNS if window is None else window
    # The current turn takes one slot of the window, so prior history is limit - 1 turns.
    query = (
        db.query(PromptRecord.turn_suspicion)
        .filter(PromptRecord.conversation_id == conversation_id)
        .filter(PromptRecord.turn_suspicion.isnot(None))
    )
    if user_id is not _UNSET_USER_ID:
        if user_id is None:
            query = query.filter(PromptRecord.user_id.is_(None))
        else:
            query = query.filter(PromptRecord.user_id == user_id)
    rows = query.order_by(PromptRecord.id.desc()).limit(max(0, limit - 1)).all()
    return [float(r[0]) for r in rows]


def load_prior_prompts(
    db,
    conversation_id: str,
    window: int = 3,
    user_id: Any = _UNSET_USER_ID,
) -> List[str]:
    """Return recent prior redacted prompts in the same owner-scoped conversation, newest first."""
    from app.models.prompt_record import PromptRecord

    query = (
        db.query(PromptRecord.redacted_prompt)
        .filter(PromptRecord.conversation_id == conversation_id)
    )
    if user_id is not _UNSET_USER_ID:
        if user_id is None:
            query = query.filter(PromptRecord.user_id.is_(None))
        else:
            query = query.filter(PromptRecord.user_id == user_id)
    rows = query.order_by(PromptRecord.id.desc()).limit(max(0, int(window))).all()
    return [str(r[0]) for r in rows if r[0]]
