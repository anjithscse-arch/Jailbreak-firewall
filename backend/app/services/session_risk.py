"""Session-level (multi-turn) risk memory.

Each user turn gets a *suspicion* score (its Layer 2 attack probability, or the rule score when a
calibrated blocking rule fired).  The scores of the last few turns of a conversation are combined
with a decayed noisy-OR so that several individually-borderline turns can add up to a verdict,
while old turns fade out and ordinary benign chat never accumulates.

    session_risk = 1 - prod_k (1 - decay**k * c_k)          (k = 0 is the current turn)
    c_k          = s_k if s_k >= noise_floor else 0

With a single turn this equals that turn's own suspicion, so single-turn behaviour is unchanged.
"""

from typing import Any, List, Mapping, Optional, Sequence

from app.config import settings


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


def load_prior_scores(db, conversation_id: str, window: Optional[int] = None) -> List[float]:
    """Return stored suspicion scores of earlier turns in this conversation, newest first."""
    from app.models.prompt_record import PromptRecord  # local import keeps the maths importable alone

    limit = settings.SESSION_WINDOW_TURNS if window is None else window
    # The current turn takes one slot of the window, so prior history is limit - 1 turns.
    rows = (
        db.query(PromptRecord.turn_suspicion)
        .filter(PromptRecord.conversation_id == conversation_id)
        .filter(PromptRecord.turn_suspicion.isnot(None))
        .order_by(PromptRecord.id.desc())
        .limit(max(0, limit - 1))
        .all()
    )
    return [float(r[0]) for r in rows]
