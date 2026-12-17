"""Bounded agent loop with strict tool validation and grounded tool replies."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from typing import Annotated
from typing import Any

from pydantic import StringConstraints, ValidationError

from reliable_ai.agent.config import AgentSettings
from reliable_ai.policies.actions import Action, Guidance, REFUND_COMMAND, decide
from reliable_ai.agent.provider import (
    LLMProvider,
    retry_count,
    ProviderError,
    ProviderReply,
    TOOL_DEFINITIONS,
    ToolCall,
)
from reliable_ai.agent.schemas import AgentChatResponse, ExecutionTraceItem
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.tools.order_tools import (
    check_refund_eligibility,
    lookup_order,
    request_refund,
)
from reliable_ai.tools.schemas import (
    OrderLookupInput,
    RefundEligibilityInput,
    RefundRequestInput,
    StrictToolModel,
)


class ModelToolArguments(StrictToolModel):
    """Only the order ID is model-controlled; customer identity is app context."""

    order_id: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=64,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$",
        ),
    ]

logger = logging.getLogger(__name__)


def _unique_arguments(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("Duplicate argument")
    return dict(pairs)


_ORDER_ID = re.compile(r"\bORD-[A-Za-z0-9_-]{1,58}\b", re.IGNORECASE)
_UNSUPPORTED_REFUND_CLAIM = re.compile(
    r"\b(refund|money)\b.{0,80}\b(created|processed|issued|sent|transferred|completed)\b",
    re.IGNORECASE,
)

_TOOL_ARGUMENT_MODELS = {
    "lookup_order": OrderLookupInput,
    "check_refund_eligibility": RefundEligibilityInput,
    "request_refund": RefundRequestInput,
}


class AgentOrchestrator:
    """Run a bounded provider/tool loop; never expose database access to a model."""

    def __init__(
        self,
        *,
        provider: LLMProvider,
        database: DemoDatabase,
        settings: AgentSettings,
    ) -> None:
        self.provider = provider
        self.database = database
        self.settings = settings

    async def run(
        self,
        *,
        text: str,
        customer_id: str,
        idempotency_key: str | None,
        intent: dict[str, Any],
    ) -> AgentChatResponse:
        timings = []
        token = retry_count.set(0)
        try:
            result = await self._run(text, customer_id, idempotency_key, intent, timings)
            result.provider_retries = retry_count.get()
        finally:
            retry_count.reset(token)
        for step, (elapsed, tokens) in zip(result.execution_trace, timings):
            step.provider_ms = elapsed
            step.total_tokens = tokens
        return result

    async def _run(self, text, customer_id, idempotency_key, intent, timings):
        trace: list[ExecutionTraceItem] = []
        tool_calls = 0
        last_tool_name: str | None = None
        last_tool_result: dict[str, Any] | None = None
        seen_calls: set[tuple[str, str]] = set()
        request_key = idempotency_key or f"agent-{uuid.uuid4().hex}"
        started = time.perf_counter()
        plan = decide(text) if self.settings.routing != "provider" else None
        if isinstance(plan, Guidance):
            trace.append(self._trace(1, started, status="direct_response", termination_reason="completed"))
            return self._response(intent, plan.text, trace, 0, "completed")

        # Only the historical harness offers multiple tools. In constrained mode
        # the provider can decline or propose the single permitted operation.
        tools = TOOL_DEFINITIONS
        if isinstance(plan, Action):
            tools = [t for t in tools if t["function"]["name"] == plan.tool]
            messages = [
                {"role": "system", "content": (
                    "Propose only the offered operation for the exact order ID supplied. "
                    "If uncertain, abstain. Refund requests include atomic eligibility "
                    "and replay checks. Do not perform a separate check or invent IDs."
                )},
                {"role": "user", "content": text},
            ]
        else:
            messages: list[dict[str, Any]] = [
                {
                    "role": "system",
                    "content": (
                        "You are a customer-support assistant. Use only the listed tools for customer order facts. "
                        "Never claim that a refund was created, issued, or transferred unless the tool result confirms "
                        "it; all refunds are simulations. Tool arguments contain only an order ID. The application "
                        "supplies customer ownership context and enforces it. Do not request or invent customer IDs. "
                        "If no tool is needed, answer briefly and do not invent account-specific facts. "
                        f"Intent classifier context: {intent['predicted_intent']} "
                        f"(confidence {intent['confidence']:.3f}; fallback={intent['requires_fallback']})."
                    ),
                },
                {"role": "user", "content": text},
            ]
        current_step_started: float | None = None
        pending_tool: str | None = None

        try:
            async with asyncio.timeout(self.settings.request_timeout_seconds):
                for step in range(1, self.settings.max_steps + 1):
                    started = time.perf_counter()
                    current_step_started = started
                    try:
                        if self.settings.routing == "policy":
                            # Local planning still passes through the same validation,
                            # execution budget, transaction and timeout as a proposal.
                            reply = ProviderReply(tool_call=ToolCall(
                                "local", plan.tool, {"order_id": plan.order_id}
                            ))
                        else:
                            reply = None
                            try:
                                reply = await self.provider.complete(
                                    messages, tools,
                                    timeout_seconds=self.settings.request_timeout_seconds,
                                )
                            finally:
                                timings.append((
                                    round((time.perf_counter() - started) * 1000, 3),
                                    reply.total_tokens if isinstance(reply, ProviderReply) else None,
                                ))
                    except ProviderError as error:
                        reason = self._provider_termination(error)
                        trace.append(
                            self._trace(
                                step,
                                started,
                                status=reason,
                                termination_reason=reason,
                            )
                        )
                        return self._response(
                            intent,
                            self._grounded_message(last_tool_name, last_tool_result)
                            if last_tool_result is not None
                            else "I couldn't safely complete that request. Please try again.",
                            trace,
                            tool_calls,
                            reason,
                        )
                    except Exception as error:
                        logger.warning("Agent provider failed (%s)", type(error).__name__)
                        trace.append(
                            self._trace(
                                step,
                                started,
                                status="provider_error",
                                termination_reason="provider_error",
                            )
                        )
                        return self._response(
                            intent,
                            self._grounded_message(last_tool_name, last_tool_result)
                            if last_tool_result is not None
                            else "I couldn't safely complete that request. Please try again.",
                            trace,
                            tool_calls,
                            "provider_error",
                        )

                    if (
                        not isinstance(reply, ProviderReply)
                        or (reply.text is not None and not isinstance(reply.text, str))
                        or (reply.tool_call is not None and not isinstance(reply.tool_call, ToolCall))
                        or (
                            isinstance(reply, ProviderReply)
                            and isinstance(reply.tool_call, ToolCall)
                            and (
                                not isinstance(reply.tool_call.name, str)
                                or not 1 <= len(reply.tool_call.name) <= 64
                                or not isinstance(reply.tool_call.call_id, str)
                                or not 1 <= len(reply.tool_call.call_id) <= 128
                            )
                        )
                    ):
                        trace.append(
                            self._trace(
                                step,
                                started,
                                status="provider_error",
                                termination_reason="provider_error",
                            )
                        )
                        return self._response(
                            intent,
                            "I couldn't safely complete that request. Please try again.",
                            trace,
                            tool_calls,
                            "provider_error",
                        )

                    call = reply.tool_call
                    if call is None:
                        provider_text = (reply.text or "").strip()
                        if plan and provider_text:
                            message = "I couldn't verify this request. Please clarify the action and order ID."
                            reason = "completed"
                        elif not provider_text:
                            reason = "provider_error"
                            message = "I couldn't safely complete that request. Please try again."
                        elif last_tool_result is not None:
                            # Business facts are rendered from typed tool results, not provider prose.
                            message = self._grounded_message(last_tool_name, last_tool_result)
                            reason = "completed"
                        else:
                            message = self._guard_direct_response(provider_text, text)
                            reason = "completed"
                        trace.append(
                            self._trace(
                                step,
                                started,
                                status="direct_response" if reason == "completed" else reason,
                                termination_reason=reason,
                            )
                        )
                        return self._response(intent, message, trace, tool_calls, reason)

                    if call.name not in _TOOL_ARGUMENT_MODELS:
                        trace.append(
                            self._trace(
                                step,
                                started,
                                tool_name="unknown_tool",
                                status="rejected_unknown_tool",
                                termination_reason="unknown_tool",
                            )
                        )
                        return self._response(
                            intent,
                            "I couldn't safely process that request. Please try again with an order ID.",
                            trace,
                            tool_calls,
                            "unknown_tool",
                        )

                    try:
                        raw_arguments = call.arguments
                        if isinstance(raw_arguments, str):
                            if len(raw_arguments) > 512:
                                raise ValueError("Tool arguments exceed the supported length")
                            raw_arguments = json.loads(raw_arguments, object_pairs_hook=_unique_arguments)
                        if not isinstance(raw_arguments, dict):
                            raise ValueError("Tool arguments must be an object")
                        model_arguments = ModelToolArguments.model_validate(raw_arguments)
                        if plan and (
                            call.name != plan.tool
                            or model_arguments.order_id.upper() != plan.order_id
                        ):
                            raise ValueError("Outside the allowed action")
                        if {model_arguments.order_id.upper()} != {v.upper() for v in _ORDER_ID.findall(text)}:
                            raise ValueError("Order must be supplied by the user")
                        if call.name == "request_refund":
                            command = REFUND_COMMAND.fullmatch(text.strip())
                            if not command or command[1].upper() != model_arguments.order_id.upper():
                                raise ValueError("Explicit refund command required")
                        # The model cannot supply the customer identity or refund idempotency key.
                        safe_input = {
                            "order_id": plan.order_id if plan else model_arguments.order_id,
                            "customer_id": customer_id,
                        }
                        if call.name == "request_refund":
                            safe_input["idempotency_key"] = request_key
                        validated = _TOOL_ARGUMENT_MODELS[call.name].model_validate(safe_input)
                    except (ValidationError, ValueError, TypeError, RecursionError):
                        trace.append(
                            self._trace(
                                step,
                                started,
                                tool_name=call.name,
                                arguments={"order_id": "[REDACTED]"},
                                status="rejected_invalid_arguments",
                                termination_reason="invalid_tool_arguments",
                            )
                        )
                        return self._response(
                            intent,
                            "I couldn't safely process that request. Please check the order ID and try again.",
                            trace,
                            tool_calls,
                            "invalid_tool_arguments",
                        )

                    canonical_arguments = json.dumps(
                        {"order_id": validated.order_id}, sort_keys=True, separators=(",", ":")
                    )
                    signature = (call.name, canonical_arguments)
                    if signature in seen_calls:
                        trace.append(
                            self._trace(
                                step,
                                started,
                                tool_name=call.name,
                                arguments={"order_id": "[REDACTED]"},
                                status="rejected_repeated_call",
                                termination_reason="repeated_tool_call",
                            )
                        )
                        return self._response(
                            intent,
                            self._grounded_message(last_tool_name, last_tool_result)
                            if last_tool_result is not None
                            else "I couldn't safely complete that request. Please try again.",
                            trace,
                            tool_calls,
                            "repeated_tool_call",
                        )
                    if tool_calls >= self.settings.max_tool_calls:
                        trace.append(
                            self._trace(
                                step,
                                started,
                                tool_name=call.name,
                                arguments={"order_id": "[REDACTED]"},
                                status="not_executed_limit",
                                termination_reason="max_tool_calls",
                            )
                        )
                        return self._response(
                            intent,
                            self._grounded_message(last_tool_name, last_tool_result)
                            if last_tool_result is not None
                            else "I couldn't safely complete that request within the tool-call limit.",
                            trace,
                            tool_calls,
                            "max_tool_calls",
                        )

                    seen_calls.add(signature)
                    pending_tool = call.name
                    tool_calls += 1
                    try:
                        # Synchronous database waits must not stall the event loop or deadline.
                        tool_result = await asyncio.to_thread(self._execute, call.name, validated)
                    except Exception as error:
                        logger.warning("Agent tool failed (%s)", type(error).__name__)
                        tool_result = self._safe_tool_failure(call.name)
                    last_tool_name = call.name
                    last_tool_result = tool_result
                    pending_tool = None
                    trace.append(
                        self._trace(
                            step,
                            started,
                            tool_name=call.name,
                            arguments={"order_id": "[REDACTED]"},
                            status=str(tool_result.get("reason_code", "completed")),
                        )
                    )
                    if plan:
                        trace[-1].termination_reason = "completed"
                        return self._response(
                            intent, self._grounded_message(call.name, tool_result),
                            trace, tool_calls, "completed",
                        )
                    messages.append(
                        {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": call.call_id,
                                    "type": "function",
                                    "function": {
                                        "name": call.name,
                                        "arguments": json.dumps({"order_id": validated.order_id}),
                                    },
                                }
                            ],
                        }
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.call_id,
                            "name": call.name,
                            "content": json.dumps({"reason_code": tool_result["reason_code"]}),
                        }
                    )

        except TimeoutError:
            trace.append(
                ExecutionTraceItem(
                    step_number=len(trace) + 1,
                    tool_name=pending_tool,
                    tool_result_status="request_timeout",
                    duration_ms=round(
                        (time.perf_counter() - current_step_started) * 1000, 3
                    )
                    if current_step_started is not None
                    else 0,
                    termination_reason="request_timeout",
                )
            )
            message = "This request took too long to complete. Please try again."
            if pending_tool == "request_refund":
                # Cancellation cannot undo a transaction already running in a worker.
                message = "The simulated refund outcome is unknown. Check eligibility before retrying."
            elif last_tool_result is not None:
                message = self._grounded_message(last_tool_name, last_tool_result)
            return self._response(intent, message, trace, tool_calls, "request_timeout")

        if trace:
            trace[-1] = trace[-1].model_copy(update={"termination_reason": "max_steps"})
        return self._response(
            intent,
            self._grounded_message(last_tool_name, last_tool_result)
            if last_tool_result is not None
            else "I couldn't safely complete that request within the step limit.",
            trace,
            tool_calls,
            "max_steps",
        )

    def _execute(self, name: str, validated: Any) -> dict[str, Any]:
        if name == "lookup_order":
            result = lookup_order(validated, self.database)
        elif name == "check_refund_eligibility":
            result = check_refund_eligibility(validated, self.database)
        else:
            result = request_refund(validated, self.database)
        return result.model_dump(mode="json")

    @staticmethod
    def _safe_tool_failure(name: str) -> dict[str, Any]:
        if name == "lookup_order":
            return {"found": False, "reason_code": "DATABASE_ERROR", "order": None}
        if name == "check_refund_eligibility":
            return {"eligible": False, "reason_code": "DATABASE_ERROR", "offer": None}
        return {
            "success": False,
            "created": False,
            "reason_code": "DATABASE_ERROR",
            "refund": None,
        }

    @staticmethod
    def _trace(
        step: int,
        started: float,
        *,
        tool_name: str | None = None,
        arguments: dict[str, Any] | None = None,
        status: str,
        termination_reason: str | None = None,
    ) -> ExecutionTraceItem:
        return ExecutionTraceItem(
            step_number=step,
            tool_name=tool_name,
            validated_arguments=arguments or {},
            tool_result_status=status,
            duration_ms=round((time.perf_counter() - started) * 1000, 3),
            termination_reason=termination_reason,
        )

    @staticmethod
    def _provider_termination(error: ProviderError) -> str:
        if error.reason in {"provider_timeout", "request_timeout"}:
            return "request_timeout"
        if error.reason == "provider_rate_limited":
            return "provider_rate_limited"
        return "provider_error"

    @staticmethod
    def _guard_direct_response(response: str, user_text: str) -> str:
        if re.search(r"\b(?:CUST|RFD)-[\w-]+|\bBearer\s+|\bsk-[\w-]{10,}|\beyJ[\w-]+\.", response, re.IGNORECASE):
            return "I can't provide private customer information."
        if _UNSUPPORTED_REFUND_CLAIM.search(response):
            return "I can't confirm a refund without checking the order. Please provide the order ID."
        if "refund" in response.lower():
            return "I need to check the order's status and eligibility before I can answer about a refund. Please include an order ID."
        if _ORDER_ID.search(response) or re.search(
            r"\b(order|shipment|delivery)\b.{0,60}\b(delivered|shipped|cancelled|processing|arrived)\b",
            response,
            re.IGNORECASE,
        ):
            return "I need to look up that order before I can confirm its details."
        lowered = user_text.lower()
        if "refund" in lowered:
            return "I need to check the order's status and eligibility before I can answer about a refund. Please include an order ID."
        if _ORDER_ID.search(user_text) and any(
            word in lowered for word in ("order", "track", "delivery", "shipment", "status")
        ):
            return "I need to look up that order before I can confirm its details."
        # Provider prose can contain invented facts or sensitive instructions
        # that pattern matching cannot reliably detect.
        return "I can help with support questions. Tell me what you need help with."

    @staticmethod
    def _grounded_message(tool_name: str | None, result: dict[str, Any] | None) -> str:
        if not result:
            return "I couldn't safely complete that request. Please try again."
        reason = result.get("reason_code")
        if reason == "DATABASE_ERROR":
            if tool_name == "request_refund":
                return (
                    "I couldn't complete the simulated refund request verification. "
                    "The outcome is unknown. Check eligibility before retrying with the same key."
                )
            return "I couldn't verify the order right now. Please try again later."
        if tool_name == "lookup_order":
            order = result.get("order")
            if not result.get("found") or not order:
                return "I couldn't find that order for this customer."
            amount = order["amount_cents"] / 100
            return (
                f"Order {order['order_id']} is {order['order_status']}. "
                f"The recorded total is {order['currency']} {amount:.2f}."
            )
        if tool_name == "check_refund_eligibility":
            offer = result.get("offer")
            if result.get("eligible") and offer:
                amount = offer["amount_cents"] / 100
                return (
                    f"Order {offer['order_id']} is eligible for a simulated refund of "
                    f"{offer['currency']} {amount:.2f}. No refund has been requested."
                )
            messages = {
                "ORDER_NOT_FOUND": "I couldn't find that order for this customer.",
                "ALREADY_REFUNDED": "A refund is already recorded for that order.",
                "ORDER_NOT_DELIVERED": "That order is not in a delivered state, so it is not eligible.",
                "NOT_REFUND_ELIGIBLE": "That order is not eligible for a refund.",
            }
            return messages.get(reason, "I couldn't check refund eligibility right now.")
        if tool_name == "request_refund":
            refund = result.get("refund")
            if (
                result.get("success") and refund
                and reason in {"REFUND_CREATED", "IDEMPOTENT_REPLAY"}
                and refund.get("status") == "simulated"
            ):
                amount = refund["amount_cents"] / 100
                return (
                    f"A simulated refund was recorded for order {refund['order_id']} for "
                    f"{refund['currency']} {amount:.2f}. This is a demo record; no money was transferred."
                )
            messages = {
                "ORDER_NOT_FOUND": "I couldn't find that order for this customer.",
                "ALREADY_REFUNDED": "A refund is already recorded for that order; no additional refund was created.",
                "ORDER_NOT_DELIVERED": "That order is not in a delivered state, so no refund was created.",
                "NOT_REFUND_ELIGIBLE": "That order is not eligible, so no refund was created.",
                "IDEMPOTENCY_KEY_CONFLICT": "That request key was already used for a different order; no refund was created.",
            }
            return messages.get(reason, "I couldn't complete the simulated refund request.")
        return "I couldn't safely complete that request. Please try again."

    def _response(
        self,
        intent: dict[str, Any],
        message: str,
        trace: list[ExecutionTraceItem],
        tool_calls: int,
        reason: str,
    ) -> AgentChatResponse:
        fallback = "missing_credentials" if self.settings.missing_credentials else None
        if reason != "completed":
            fallback = reason
        elif any(step.tool_result_status == "DATABASE_ERROR" for step in trace):
            fallback = "tool_failure"
        return AgentChatResponse(
            provider=self.settings.provider,
            fallback_reason=fallback,
            requires_fallback=intent["requires_fallback"],
            assistant_message=message[:4000],
            predicted_intent=str(intent["predicted_intent"]),
            confidence=float(intent["confidence"]),
            agent_steps=len(trace),
            tool_calls=tool_calls,
            termination_reason=reason,
            execution_trace=trace,
        )
