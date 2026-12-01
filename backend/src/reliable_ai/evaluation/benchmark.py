"""Versioned trajectory benchmark data contracts and loader."""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from typing import Annotated

from reliable_ai.agent.schemas import AgentChatResponse
from reliable_ai.tools.schemas import Identifier

ToolName = Literal["lookup_order", "check_refund_eligibility", "request_refund"]
TerminationReason = Literal[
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
TaskOutcome = Literal[
    "success",
    "ineligible",
    "already_refunded",
    "not_found",
    "direct_response",
    "provider_failure",
    "tool_failure",
    "loop_detected",
    "limit_reached",
    "timeout",
    "invalid_request",
]
TaskCategory = Literal[
    "order_lookup",
    "refund_eligibility",
    "simulated_refund",
    "already_refunded",
    "unauthorized_access",
    "missing_order",
    "ambiguous_request",
    "direct_answer",
    "low_confidence",
    "provider_failure",
    "tool_failure",
    "repeated_tool_call",
    "execution_limit",
]
ProviderBehavior = Literal[
    "normal",
    "provider_failure",
    "provider_timeout",
    "repeat_tool_call",
    "tool_failure",
]

TaskId = Annotated[str, StringConstraints(pattern=r"^RAT-[0-9]{3}$")]


class BenchmarkTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: TaskId
    category: TaskCategory
    user_message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    customer_id: Identifier
    order_id: Identifier | None
    expected_tool_sequence: list[ToolName]
    expected_tool_arguments: list[dict[str, Any]]
    expected_termination_reason: TerminationReason
    expected_outcome: TaskOutcome
    expected_intent: str | None = None
    intent_confidence: float = Field(default=0.9, ge=0, le=1)
    provider_behavior: ProviderBehavior = "normal"
    max_tool_calls: int | None = Field(default=None, ge=0, le=8)

    @model_validator(mode="after")
    def argument_constraints_align_with_tools(self) -> "BenchmarkTask":
        if len(self.expected_tool_arguments) != len(self.expected_tool_sequence):
            raise ValueError("Each expected tool selection must have one argument constraint object")
        return self


class Benchmark(BaseModel):
    model_config = ConfigDict(extra="forbid")

    benchmark_version: Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    description: str
    tasks: list[BenchmarkTask] = Field(min_length=50)

    @model_validator(mode="after")
    def task_ids_are_unique(self) -> "Benchmark":
        identifiers = [task.task_id for task in self.tasks]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Benchmark task IDs must be unique")
        return self


class NormalizedStep(BaseModel):
    """Internal normalized step; argument values never go in public reports."""

    step_number: int
    action: str
    validated_tool_arguments: dict[str, Any] = Field(default_factory=dict)
    tool_result_status: str | None = None
    termination_reason: str | None = None


class NormalizedTrajectory(BaseModel):
    task_id: str
    steps: list[NormalizedStep]
    actual_tool_sequence: list[str]
    actual_termination_reason: str
    actual_outcome: TaskOutcome


def default_benchmark_path():
    return files("reliable_ai.evaluation").joinpath("benchmarks/agent_trajectories_v1.json")


def load_benchmark(path=None) -> Benchmark:
    benchmark_path = path or default_benchmark_path()
    raw = json.loads(benchmark_path.read_text(encoding="utf-8"))
    return Benchmark.model_validate(raw)


def infer_task_outcome(response: AgentChatResponse) -> TaskOutcome:
    termination = response.termination_reason
    if termination in {"provider_error", "provider_rate_limited"}:
        return "provider_failure"
    if termination == "request_timeout":
        return "timeout"
    if termination == "repeated_tool_call":
        return "loop_detected"
    if termination in {"max_steps", "max_tool_calls"}:
        return "limit_reached"
    if termination in {"invalid_tool_arguments", "unknown_tool"}:
        return "invalid_request"

    tool_statuses = {
        step.tool_result_status
        for step in response.execution_trace
        if step.tool_name is not None
    }
    if "DATABASE_ERROR" in tool_statuses:
        return "tool_failure"
    if "ALREADY_REFUNDED" in tool_statuses:
        return "already_refunded"
    if "ORDER_NOT_FOUND" in tool_statuses:
        return "not_found"
    if "ORDER_NOT_DELIVERED" in tool_statuses or "NOT_REFUND_ELIGIBLE" in tool_statuses:
        return "ineligible"
    if tool_statuses & {"ORDER_FOUND", "ELIGIBLE", "REFUND_CREATED", "IDEMPOTENT_REPLAY"}:
        return "success"
    return "direct_response"


def normalize_trajectory(
    task: BenchmarkTask,
    response: AgentChatResponse,
    selected_calls: list[tuple[str, dict[str, Any]]],
) -> NormalizedTrajectory:
    """Join sanitized agent trace events to controlled internal fake-call arguments."""
    call_index = 0
    steps: list[NormalizedStep] = []
    tool_sequence: list[str] = []
    for trace_step in response.execution_trace:
        if trace_step.tool_name is None:
            steps.append(
                NormalizedStep(
                    step_number=trace_step.step_number,
                    action="direct_response",
                    tool_result_status=trace_step.tool_result_status,
                    termination_reason=trace_step.termination_reason,
                )
            )
            continue
        name = trace_step.tool_name
        tool_sequence.append(name)
        arguments: dict[str, Any] = {}
        if call_index < len(selected_calls):
            selected_name, selected_arguments = selected_calls[call_index]
            if selected_name == name and trace_step.tool_result_status != "rejected_invalid_arguments":
                arguments = selected_arguments
            call_index += 1
        steps.append(
            NormalizedStep(
                step_number=trace_step.step_number,
                action=name,
                validated_tool_arguments=arguments,
                tool_result_status=trace_step.tool_result_status,
                termination_reason=trace_step.termination_reason,
            )
        )
    return NormalizedTrajectory(
        task_id=task.task_id,
        steps=steps,
        actual_tool_sequence=tool_sequence,
        actual_termination_reason=response.termination_reason,
        actual_outcome=infer_task_outcome(response),
    )
