"""LLM Gateway Chat endpoint with mandatory firewall interception."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.firewall import ChatRequest, ChatResponse, ChatMessage, AnalyzePromptRequest
from app.services.firewall_service import firewall_service

router = APIRouter(prefix="/api/llm", tags=["LLM Gateway"])


@router.post("/chat", response_model=ChatResponse, summary="Secure chat with LLM")
async def chat_gateway(request: ChatRequest, db: Session = Depends(get_db)):
    """Inspect all user conversation turns via firewall before routing final turn to upstream LLM."""
    user_messages = [m.content for m in request.messages if m.role == "user" and m.content]

    if not user_messages:
        raise HTTPException(status_code=400, detail="No user message found in conversation payload.")

    # 1. Inspect every user message; only forward the final turn if all prior turns are ALLOW
    last_idx = len(user_messages) - 1
    firewall_verdict = None
    for idx, user_prompt in enumerate(user_messages):
        firewall_req = AnalyzePromptRequest(
            prompt=user_prompt,
            forward_to_llm=(idx == last_idx),
            llm_provider=request.provider,
            llm_model=request.model,
        )
        firewall_verdict = await firewall_service.analyze_prompt(firewall_req, db=db)

        # 2. Enforce strict isolation: If BLOCKED or REVIEW on any turn, never forward or return LLM response
        if firewall_verdict.decision in ("BLOCK", "REVIEW"):
            return ChatResponse(
                firewall=firewall_verdict,
                message=ChatMessage(
                    role="assistant",
                    content=firewall_verdict.blocked_message or "Prompt was blocked by security firewall."
                ),
                blocked=True,
            )

    # 3. All user turns were ALLOWED; return assistant response from upstream LLM
    return ChatResponse(
        firewall=firewall_verdict,
        message=ChatMessage(
            role="assistant",
            content=firewall_verdict.llm_response or "Prompt verified safe."
        ),
        blocked=False,
    )
