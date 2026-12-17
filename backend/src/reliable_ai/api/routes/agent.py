"""Customer-support agent chat endpoint."""

import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, Request

from reliable_ai.agent.schemas import AgentChatRequest, AgentChatResponse
from reliable_ai.api.routes.auth import get_current_user
from reliable_ai.auth.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])
logger = logging.getLogger(__name__)


@router.post("/chat", response_model=AgentChatResponse)
async def chat(
    body: AgentChatRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> AgentChatResponse:
    """Classify and safely handle a message using only approved local tools."""
    budget = getattr(request.app.state, "chat_budget", None)
    if budget is not None:
        budget.check(user.username)
    model_service = getattr(request.app.state, "intent_model", None)
    agent_service = getattr(request.app.state, "agent_service", None)
    if model_service is None or not model_service.is_loaded or agent_service is None:
        raise HTTPException(status_code=503, detail="Agent service is unavailable")

    try:
        intent = model_service.predict_for_chat(body.text, user.customer_id)
    except Exception as error:
        # Only the exception type is logged; the user message and internal details are omitted.
        logger.warning("Agent intent classification failed (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Agent service is unavailable") from None

    request_key = body.idempotency_key
    if request_key and getattr(request.app.state, "public_demo", False):
        # Keep a visitor's client keys independent of any other visitor.
        request_key = hashlib.sha256(f"{user.customer_id}:{request_key}".encode()).hexdigest()
    result = await agent_service.run(
        text=body.text,
        customer_id=user.customer_id,
        idempotency_key=request_key,
        intent=intent,
    )
    request.state.agent_summary = result.model_dump(include={
        "provider", "provider_retries", "agent_steps", "tool_calls", "termination_reason",
        "fallback_reason", "requires_fallback", "execution_trace",
    })
    return result
