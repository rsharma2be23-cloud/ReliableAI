"""Public request, response, and trace contracts for agent chat."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from reliable_ai.api.settings import MAX_TEXT_LENGTH
from reliable_ai.tools.schemas import IdempotencyKey, Identifier

AgentMessage = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH),
]


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: AgentMessage
    customer_id: Identifier = Field(
        description="Demo customer identifier. A production service must derive this from authenticated identity."
    )
    idempotency_key: IdempotencyKey | None = None


class ExecutionTraceItem(BaseModel):
    step_number: int = Field(ge=1)
    tool_name: str | None = None
    validated_arguments: dict[str, Any] = Field(default_factory=dict)
    tool_result_status: str | None = None
    duration_ms: float = Field(ge=0)
    termination_reason: str | None = None


class AgentChatResponse(BaseModel):
    assistant_message: str
    predicted_intent: str
    confidence: float = Field(ge=0, le=1)
    agent_steps: int = Field(ge=0)
    tool_calls: int = Field(ge=0)
    termination_reason: Literal[
        "completed",
        "max_steps",
        "max_tool_calls",
        "repeated_tool_call",
        "unknown_tool",
        "invalid_tool_arguments",
        "provider_error",
        "provider_rate_limited",
        "request_timeout",
        "intent_unavailable",
    ]
    execution_trace: list[ExecutionTraceItem]
