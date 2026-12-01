"""LLM provider boundary and small OpenAI-compatible/fake implementations."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Protocol, Sequence

import httpx

from reliable_ai.agent.config import AgentSettings


class ProviderError(RuntimeError):
    """Safe provider failure identified by a stable internal reason code."""

    def __init__(self, reason: str = "provider_error") -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: Any


@dataclass(frozen=True)
class ProviderReply:
    text: str | None = None
    tool_call: ToolCall | None = None


class LLMProvider(Protocol):
    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        timeout_seconds: float,
    ) -> ProviderReply: ...


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order",
            "description": "Look up the supplied order ID for the customer context provided by the application.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "maxLength": 64}},
                "required": ["order_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_refund_eligibility",
            "description": "Check whether the supplied order can receive a simulated refund. This does not create one.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "maxLength": 64}},
                "required": ["order_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_refund",
            "description": "Request a local simulated refund for an order. It never transfers money.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "maxLength": 64}},
                "required": ["order_id"],
                "additionalProperties": False,
            },
        },
    },
]


class OpenAICompatibleProvider:
    """Call a chat-completions endpoint without exposing provider details."""

    def __init__(self, settings: AgentSettings, api_key: str) -> None:
        self.settings = settings
        self._api_key = api_key

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        timeout_seconds: float,
    ) -> ProviderReply:
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(
                    f"{self.settings.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": self.settings.model,
                        "messages": list(messages),
                        "tools": list(tools),
                        "tool_choice": "auto",
                        "parallel_tool_calls": False,
                    },
                )
            if response.status_code == 429:
                raise ProviderError("provider_rate_limited")
            response.raise_for_status()
            payload = response.json()
            message = payload["choices"][0]["message"]
            calls = message.get("tool_calls") or []
            if len(calls) > 1:
                raise ProviderError("provider_error")
            if calls:
                function = calls[0]["function"]
                return ProviderReply(
                    tool_call=ToolCall(
                        call_id=str(calls[0].get("id") or "tool-call"),
                        name=str(function["name"]),
                        arguments=function.get("arguments"),
                    )
                )
            content = message.get("content")
            if not isinstance(content, str):
                raise ProviderError("provider_error")
            return ProviderReply(text=content)
        except ProviderError:
            raise
        except httpx.TimeoutException:
            raise ProviderError("provider_timeout") from None
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 429:
                raise ProviderError("provider_rate_limited") from None
            raise ProviderError("provider_error") from None
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("provider_error") from None


class FakeProvider:
    """Deterministic local provider for development and offline tests, not an LLM."""

    _ORDER_ID = re.compile(r"\bORD-[A-Za-z0-9_-]{1,58}\b", re.IGNORECASE)

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        timeout_seconds: float,
    ) -> ProviderReply:
        del tools, timeout_seconds
        latest_tool = next((item for item in reversed(messages) if item.get("role") == "tool"), None)
        if latest_tool is not None:
            return ProviderReply(text="I checked the requested order information.")

        user_message = next(
            (str(item.get("content", "")) for item in reversed(messages) if item.get("role") == "user"),
            "",
        )
        lowered = user_message.lower()
        order_match = self._ORDER_ID.search(user_message)
        if not order_match:
            return ProviderReply(
                text="I can help with support questions. Tell me what you need help with."
            )

        order_id = order_match.group(0).upper()
        if "refund" in lowered and any(word in lowered for word in ("request", "issue", "start", "process")):
            name = "request_refund"
        elif "refund" in lowered:
            name = "check_refund_eligibility"
        elif any(
            word in lowered
            for word in ("order", "track", "delivery", "shipment", "status", "arrive", "look up", "lookup")
        ):
            name = "lookup_order"
        else:
            return ProviderReply(text="I can help with order lookup and refund questions.")
        return ProviderReply(
            tool_call=ToolCall(call_id="fake-tool-call", name=name, arguments={"order_id": order_id})
        )


def build_provider(settings: AgentSettings) -> LLMProvider:
    """Select the configured provider; missing credentials always use the fake."""
    if settings.provider == "openai":
        import os

        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if api_key:
            return OpenAICompatibleProvider(settings, api_key)
    return FakeProvider()
