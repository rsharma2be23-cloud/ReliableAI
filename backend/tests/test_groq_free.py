import asyncio
import json
import sqlite3

import httpx
import pytest
from reliable_ai.agent.provider import FakeProvider
from reliable_ai.evaluation import groq_quota
from reliable_ai.evaluation.groq_free import KEY_ENV, MODELS, Limits, run
from reliable_ai.evaluation.groq_quota import Quota, QuotaStop, duration

LIMITS = Limits(rpm=10, rpd=100, tpm=8000, tpd=200000)
OPT_IN = {"authorized": True, "free_plan": True, "revision": "mock-test"}


async def response(request):
    assert request.url == "https://api.groq.com/openai/v1/chat/completions"
    body = json.loads(request.content)
    assert body["temperature"] == 0
    assert body["max_completion_tokens"] == 768 and body["reasoning_effort"] == "low"
    assert body["parallel_tool_calls"] is False
    assert body["service_tier"] == "on_demand"
    assert all("strict" not in tool["function"] for tool in body["tools"])
    if body["model"].startswith("openai/"):
        assert body["include_reasoning"] is False and "reasoning_format" not in body
    else:
        assert body["reasoning_format"] == "hidden" and "include_reasoning" not in body
    # Use the deterministic decisions to verify the full existing scorer and tools.
    reply = await FakeProvider().complete(
        body["messages"], body["tools"], timeout_seconds=4
    )
    message = {"content": reply.text}
    if reply.tool_call:
        tool = reply.tool_call
        message["tool_calls"] = [
            {
                "id": tool.call_id,
                "type": "function",
                "function": {
                    "name": tool.name,
                    "arguments": json.dumps(tool.arguments),
                },
            }
        ]
    return httpx.Response(
        200,
        json={
            "model": body["model"],
            "choices": [{"message": message}],
            "usage": {"prompt_tokens": 400, "completion_tokens": 40},
        },
    )


def test_free_plan_and_credential_required(monkeypatch):
    conn = sqlite3.connect(":memory:")
    for flags in ({}, {"authorized": True}, {"free_plan": True}):
        with pytest.raises(ValueError, match="confirmation"):
            asyncio.run(run(LIMITS, conn, revision="test", **flags))
    monkeypatch.delenv(KEY_ENV, raising=False)
    with pytest.raises(ValueError, match="missing"):
        asyncio.run(run(LIMITS, conn, **OPT_IN))


def test_smoke_panel_rate_limit_and_resume(monkeypatch, tmp_path):
    monkeypatch.setenv(KEY_ENV, "private-fixture")
    now = [100_000.0]
    monkeypatch.setattr(groq_quota, "time", lambda: now[0])
    calls = []

    async def handler(request):
        body = json.loads(request.content)
        now[0] += 900  # Advance the mock clock, without bypassing rolling limits.
        calls.append(body["model"])
        if len(calls) == 9:
            return httpx.Response(429, headers={"retry-after": "2"})
        return await response(request)

    db = tmp_path / "checkpoint.db"
    with sqlite3.connect(db) as conn:
        result = asyncio.run(
            run(LIMITS, conn, transport=httpx.MockTransport(handler), **OPT_IN)
        )
        assert result["status"] == "http_429" and result["completed_panel_cases"] == 1
        assert len(result["interrupted"]) == 1
        assert result["interrupted"][0]["row"]["attempts"][0]["http"] == 429
        assert len(result["attempt_ledger"]) == 9
    with sqlite3.connect(db) as conn:
        result = asyncio.run(
            run(LIMITS, conn, transport=httpx.MockTransport(handler), **OPT_IN)
        )
        assert result["status"] == "upstream_quota_wait_for_reset" and len(calls) == 9
        now[0] += 3
        final = asyncio.run(
            run(LIMITS, conn, transport=httpx.MockTransport(handler), **OPT_IN)
        )
        assert final["status"] == "complete" and final["completed_panel_cases"] == 123
        assert len(final["interrupted"]) == 1 and not final["live"]
        assert all(arm["summary"]["passed"] == 41 for arm in final["summary"])
        assert all(len(final["rows"]["smoke"][model]) == 1 for model in MODELS)
        assert sum(row["used_input"] or 0 for row in final["attempt_ledger"]) > 0
        assert all(
            secret not in json.dumps(final)
            for secret in ("private-fixture", "CUST-", "ORD-")
        )
        previous = len(calls)
        asyncio.run(run(LIMITS, conn, transport=httpx.MockTransport(handler), **OPT_IN))
        assert len(calls) == previous


@pytest.mark.parametrize("status", [400, 402, 403])
def test_bad_smoke_blocks_panel(monkeypatch, status):
    monkeypatch.setenv(KEY_ENV, "private-fixture")
    conn = sqlite3.connect(":memory:")
    result = asyncio.run(
        run(
            LIMITS,
            conn,
            transport=httpx.MockTransport(lambda request: httpx.Response(status)),
            **OPT_IN,
        )
    )
    assert result["status"] == ("smoke_failed" if status == 400 else f"http_{status}")
    assert result["completed_panel_cases"] == 0 and len(result["attempt_ledger"]) == 1


def test_rolling_minute_daily_and_crash_reservations(monkeypatch):
    now = [100_000]
    monkeypatch.setattr(groq_quota, "time", lambda: now[0])
    conn = sqlite3.connect(":memory:")
    limits = Limits(rpm=1, rpd=2, tpm=1000, tpd=2000)
    q = Quota(conn, "test", limits, 10)
    q.identity = ("panel", MODELS[0], "case-1")
    asyncio.run(q.reserve(600, 150))
    with pytest.raises(QuotaStop, match="during_case"):
        asyncio.run(q.reserve(100, 100))
    now[0] += 61
    # Restart from the same ledger, retaining the first unresolved reservation.
    q = Quota(conn, "test", limits, 10)
    q.identity = ("panel", MODELS[1], "case-2")
    asyncio.run(q.reserve(600, 150))
    now[0] += 61
    with pytest.raises(QuotaStop, match="daily_limit"):
        asyncio.run(q.reserve(1, 1))
    assert duration("2m59.56s") == pytest.approx(179.56)
    assert duration("7.66s") == pytest.approx(7.66)


@pytest.mark.parametrize("qwen_recheck_passes", [True, False])
def test_reviewed_continuation_preserves_original_smokes_and_quota(
    monkeypatch, qwen_recheck_passes
):
    monkeypatch.setenv(KEY_ENV, "private-fixture")
    now = [100_000.0]
    monkeypatch.setattr(groq_quota, "time", lambda: now[0])
    conn = sqlite3.connect(":memory:")
    requests = []
    phase = ["original"]

    async def serve(request):
        model = json.loads(request.content)["model"]
        requests.append(model)
        now[0] += 900
        if model == MODELS[-1] and (
            phase[0] == "original" or phase[0] == "recheck" and not qwen_recheck_passes
        ):
            return httpx.Response(
                400,
                json={
                    "error": {
                        "type": "invalid_request_error",
                        "code": "tool_use_failed",
                        "param": "tools[0].secret-param",
                        "message": "secret-message for reasoning_format",
                        "failed_generation": "raw-secret-reasoning",
                    }
                },
            )
        return await response(request)

    transport = httpx.MockTransport(serve)
    original = asyncio.run(run(LIMITS, conn, transport=transport, **OPT_IN))
    assert original["status"] == "smoke_failed"
    assert len(requests) == 5
    assert original["completed_panel_cases"] == 0
    assert not any(
        secret in json.dumps(original)
        for secret in (
            "private-fixture",
            "secret-param",
            "secret-message",
            "raw-secret-reasoning",
        )
    )
    error = original["rows"]["smoke"][MODELS[-1]][0]["attempts"][0]["provider_error"]
    assert error == {
        "code": "tool_use_failed",
        "type": "invalid_request_error",
        "param": "tools",
        "mentioned_fields": ["reasoning_format"],
        "failed_generation_present": True,
    }

    phase[0] = "recheck"
    opts = OPT_IN | {"revision": "reviewed-test", "transport": transport}
    with pytest.raises(ValueError, match="revision changed"):
        asyncio.run(run(LIMITS, conn, mode="qwen-diagnostic", **opts))
    checked = asyncio.run(
        run(LIMITS, conn, mode="qwen-diagnostic", reviewed_from="mock-test", **opts)
    )
    assert checked["revision_history"][0]["from"] == "mock-test"
    assert checked["revision_history"][0]["to"] == "reviewed-test"
    assert checked["rows"]["smoke"] == original["rows"]["smoke"]
    assert checked["attempt_ledger"][:5] == original["attempt_ledger"]
    assert requests[5:] == [MODELS[-1]] * (2 if qwen_recheck_passes else 1)
    assert checked["completed_panel_cases"] == 0
    assert checked["status"] == ("complete" if qwen_recheck_passes else "smoke_failed")
    before = len(requests)
    asyncio.run(run(LIMITS, conn, mode="qwen-diagnostic", **opts))
    assert len(requests) == before

    phase[0] = "panel"
    if qwen_recheck_passes:
        with pytest.raises(ValueError, match="unsuccessful Qwen recheck"):
            asyncio.run(run(LIMITS, conn, mode="oss-only", **opts))
        panel = asyncio.run(run(LIMITS, conn, **opts))
        assert panel["completed_panel_cases"] == panel["planned_panel_cases"] == 123
    else:
        blocked = asyncio.run(run(LIMITS, conn, **opts))
        assert blocked["status"] == "smoke_failed" and len(requests) == before
        panel = asyncio.run(run(LIMITS, conn, mode="oss-only", **opts))
        assert panel["completed_panel_cases"] == panel["planned_panel_cases"] == 82
        assert not panel["rows"]["panel"] and len(panel["rows"]["oss_panel"]) == 2
        assert MODELS[-1] not in requests[before:]
    assert (
        panel["status"] == "complete"
        and panel["rows"]["smoke"] == original["rows"]["smoke"]
    )
    assert panel["attempt_ledger"][:before] == checked["attempt_ledger"]


def test_diagnostic_cap_counts_saved_reservations(monkeypatch):
    now = [100_000.0]
    monkeypatch.setattr(groq_quota, "time", lambda: now[0])
    conn = sqlite3.connect(":memory:")
    for _ in range(2):
        quota = Quota(conn, "test", LIMITS, 504)
        quota.identity = ("qwen_recheck", MODELS[-1], "case")
        asyncio.run(quota.reserve(200, 100))
        now[0] += 61
    with pytest.raises(QuotaStop, match="diagnostic_attempt_limit"):
        asyncio.run(quota.reserve(200, 100))
