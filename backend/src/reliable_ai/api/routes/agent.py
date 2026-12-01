"""Customer-support agent chat endpoint."""

import logging

from fastapi import APIRouter, HTTPException, Request

from reliable_ai.agent.schemas import AgentChatRequest, AgentChatResponse

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])
logger = logging.getLogger(__name__)


@router.post("/chat", response_model=AgentChatResponse)
async def chat(body: AgentChatRequest, request: Request) -> AgentChatResponse:
    """Classify and safely handle a message using only approved local tools."""
    model_service = getattr(request.app.state, "intent_model", None)
    agent_service = getattr(request.app.state, "agent_service", None)
    if model_service is None or not model_service.is_loaded or agent_service is None:
        raise HTTPException(status_code=503, detail="Agent service is unavailable")

    try:
        intent = model_service.predict(body.text)
    except Exception as error:
        # Only the exception type is logged; the user message and internal details are omitted.
        logger.warning("Agent intent classification failed (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Agent service is unavailable") from None

    return await agent_service.run(
        text=body.text,
        customer_id=body.customer_id,
        idempotency_key=body.idempotency_key,
        intent=intent,
    )
