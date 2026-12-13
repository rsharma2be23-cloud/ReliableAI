import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import (
    TOOL_DEFINITIONS,
    OpenAICompatibleProvider,
    ProviderError,
    build_provider,
    FakeProvider,
)


def complete(handler, **settings):
    provider = OpenAICompatibleProvider(
        AgentSettings(**settings), "test-only", transport=httpx.MockTransport(handler)
    )
    return asyncio.run(provider.complete([], TOOL_DEFINITIONS, timeout_seconds=2))


def test_structured_exchange(monkeypatch):
    waits = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", waits)
    codes = iter([503, 429, 200])

    def send(request):
        assert request.headers["authorization"] == "Bearer test-only"
        assert request.url.path == "/v1/chat/completions"
        body = json.loads(request.content)
        assert body["parallel_tool_calls"] is False
        assert all(t["function"]["strict"] for t in body["tools"])
        call = {
            "id": "a",
            "type": "function",
            "function": {
                "name": "lookup_order",
                "arguments": '{"order_id":"ORD-DEMO-1001"}',
            },
        }
        return httpx.Response(
            next(codes), json={"choices": [{"message": {"tool_calls": [call]}}]}
        )

    assert complete(send).tool_call.name == "lookup_order"
    assert [c.args[0] for c in waits.await_args_list] == [0.25, 0.5]


@pytest.mark.parametrize(
    "status,count,reason",
    [
        (429, 3, "provider_rate_limited"),
        (503, 3, "provider_error"),
        (401, 1, "provider_error"),
        (400, 1, "provider_error"),
        (502, 3, "provider_error"),
    ],
)
def test_retry_bound(monkeypatch, status, count, reason):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    send = AsyncMock(return_value=httpx.Response(status, text="private body"))
    with pytest.raises(ProviderError) as exc:
        complete(send)
    assert str(exc.value) == reason and send.await_count == count


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"choices": []},
        {"choices": [{"message": []}]},
        {"choices": [{"message": {"content": " "}}]},
        {"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]},
        {"choices": [{"message": {"tool_calls": [{}, {}]}}]},
        {"choices": [{"message": {"tool_calls": [{"function": {}}]}}]},
    ],
)
def test_malformed_never_retried(body):
    send = AsyncMock(return_value=httpx.Response(200, json=body))
    with pytest.raises(ProviderError, match="provider_error"):
        complete(send)
    assert send.await_count == 1


def test_timeout_and_connection(monkeypatch):
    async def slow(request):
        await asyncio.sleep(1)

    with pytest.raises(ProviderError, match="provider_timeout"):
        complete(slow, provider_timeout_seconds=0.1, max_retries=0)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    send = AsyncMock(
        side_effect=[
            httpx.ConnectError("down"),
            httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}),
        ]
    )
    assert complete(send).text == "ok"


def test_provider_opt_in(monkeypatch):
    monkeypatch.delenv("RELIABLEAI_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    assert isinstance(build_provider(AgentSettings.from_environment()), FakeProvider)
    monkeypatch.setenv("RELIABLEAI_LLM_PROVIDER", "openai")
    assert isinstance(
        build_provider(AgentSettings.from_environment()), OpenAICompatibleProvider
    )
    monkeypatch.delenv("OPENAI_API_KEY")
    assert AgentSettings.from_environment().missing_credentials
    with pytest.raises(ValueError):
        AgentSettings(max_retries=5)
