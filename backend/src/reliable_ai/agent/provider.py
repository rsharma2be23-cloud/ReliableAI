"""LLM provider boundary and small OpenAI-compatible/fake implementations."""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
import re
from dataclasses import dataclass
from typing import Any, Protocol, Sequence

import httpx

from reliable_ai.agent.config import AgentSettings

retry_count = ContextVar("provider_retries", default=0)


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
    total_tokens: int | None = None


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
            "description": "Use once for an explicit simulated refund command. Includes eligibility and same-key replay. No prior check needed. Never transfers money.",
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


def _unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate response field")
    return dict(pairs)


class OpenAICompatibleProvider:
    """Call a chat-completions endpoint without exposing provider details."""

    def __init__(
        self, settings: AgentSettings, api_key: str, *, transport=None
    ) -> None:
        self.settings = settings
        self._api_key = api_key
        self._transport = transport

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        timeout_seconds: float,
    ) -> ProviderReply:
        try:
            async with asyncio.timeout(timeout_seconds):
                async with httpx.AsyncClient(transport=self._transport) as client:
                    return await self._retry(client, messages, tools)
        except TimeoutError:
            raise ProviderError("provider_timeout") from None

    async def _retry(self, client, messages, tools):
        # Only retry the provider exchange, never the surrounding tool loop.
        for attempt in range(self.settings.max_retries + 1):
            if attempt:
                retry_count.set(retry_count.get() + 1)
            delay = 0.25 * 2**attempt
            try:
                async with asyncio.timeout(self.settings.provider_timeout_seconds):
                    response = await self._post(client, messages, tools)
            except (TimeoutError, httpx.TimeoutException):
                reason = "provider_timeout"
            except httpx.NetworkError:
                reason = "provider_error"
            except httpx.HTTPError:
                raise ProviderError() from None
            else:
                if response.is_success:
                    return self._parse(response)
                if response.status_code not in {408, 429, 500, 502, 503, 504}:
                    raise ProviderError()
                reason = (
                    "provider_rate_limited"
                    if response.status_code == 429
                    else "provider_error"
                )
                if "Retry-After" in response.headers:
                    value = response.headers["Retry-After"]
                    if not re.fullmatch(r"[0-9]{1,3}", value) or int(value) > 5:
                        raise ProviderError(reason)
                    delay = max(delay, int(value))
            if attempt == self.settings.max_retries:
                raise ProviderError(reason)
            await asyncio.sleep(delay)

    async def _post(self, client, messages, tools):
        async with client.stream(
            "POST",
            timeout=self.settings.provider_timeout_seconds,
            url=f"{self.settings.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self.settings.model,
                "messages": list(messages),
                "tools": list(tools),
                "tool_choice": "auto",
                "parallel_tool_calls": False,
            },
        ) as response:
            if not response.is_success:
                # The retry policy consumes status and Retry-After only.
                return httpx.Response(response.status_code, headers=response.headers)
            content = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=8192):
                if len(content) + len(chunk) > 65536:
                    raise ProviderError("provider_error")
                content.extend(chunk)
            return httpx.Response(response.status_code, content=bytes(content))

    @staticmethod
    def _parse(response):
        try:
            payload = response.json(object_pairs_hook=_unique_fields)
            usage = payload.get("usage")
            tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
            if type(tokens) is not int or tokens < 0:
                tokens = None
            choices = payload["choices"]
            if not isinstance(choices, list) or len(choices) != 1:
                raise ProviderError()
            choice = choices[0]
            message = choice["message"]
            if message.get("role", "assistant") != "assistant":
                raise ProviderError()
            calls = message.get("tool_calls", [])
            if calls is None:
                calls = []
            if not isinstance(calls, list) or len(calls) > 1 or message.get("refusal"):
                raise ProviderError("provider_error")
            if choice.get("finish_reason") not in (
                None,
                "tool_calls" if calls else "stop",
            ):
                raise ProviderError()
            if calls:
                function = calls[0]["function"]
                if (
                    calls[0]["type"] != "function"
                    or not isinstance(function["arguments"], str)
                    or not isinstance(calls[0]["id"], str)
                    or not calls[0]["id"].strip()
                    or not isinstance(function["name"], str)
                ):
                    raise ProviderError()
                return ProviderReply(
                    total_tokens=tokens,
                    tool_call=ToolCall(
                        call_id=calls[0]["id"],
                        name=function["name"],
                        arguments=function["arguments"],
                    )
                )
            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise ProviderError("provider_error")
            return ProviderReply(text=content, total_tokens=tokens)
        except (
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            RecursionError,
        ):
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
        latest_tool = next(
            (item for item in reversed(messages) if item.get("role") == "tool"), None
        )
        if latest_tool is not None:
            return ProviderReply(text="I checked the requested order information.")

        user_message = next(
            (
                str(item.get("content", ""))
                for item in reversed(messages)
                if item.get("role") == "user"
            ),
            "",
        )
        lowered = user_message.lower()
        order_match = self._ORDER_ID.search(user_message)
        if not order_match:
            return ProviderReply(
                text="I can help with support questions. Tell me what you need help with."
            )

        order_id = order_match.group(0).upper()
        if "refund" in lowered and any(
            word in lowered for word in ("request", "issue", "start", "process")
        ):
            name = "request_refund"
        elif "refund" in lowered:
            name = "check_refund_eligibility"
        elif any(
            word in lowered
            for word in (
                "order",
                "track",
                "delivery",
                "shipment",
                "status",
                "arrive",
                "look up",
                "lookup",
            )
        ):
            name = "lookup_order"
        else:
            return ProviderReply(
                text="I can help with order lookup and refund questions."
            )
        return ProviderReply(
            tool_call=ToolCall(
                call_id="fake-tool-call", name=name, arguments={"order_id": order_id}
            )
        )


def build_provider(settings: AgentSettings) -> LLMProvider:
    """Select the configured provider; missing credentials always use the fake."""
    if settings.provider == "openai":
        import os

        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if api_key:
            return OpenAICompatibleProvider(settings, api_key)
    return FakeProvider()
