"""Offline end-to-end transport checks. Never read a live key or shared checkpoint."""

import asyncio
import json
from contextlib import closing
import sqlite3

import httpx
import pytest
from phase27c_live import run_stage, cases, STAGES, ENDPOINT
from phase27b_protocol import LIMITS, protocol
from reliable_ai.evaluation import groq_quota
from reliable_ai.agent.provider import FakeProvider, ToolCall, ProviderReply

A, B, C = STAGES


@pytest.fixture
def runner(tmp_path, monkeypatch):
    clock = [100000.0]
    monkeypatch.setattr(groq_quota, "time", lambda: clock[0])
    tasks = cases()
    pilot = {c.text: c for k, c in tasks.items() if k.startswith("dev-")}
    requests = []
    faults = {}

    async def mock(req):
        assert str(req.url) == ENDPOINT + "/chat/completions"
        clock[0] += 300
        body = json.loads(req.content)
        assert body["model"] in protocol()["models"]
        assert body["max_completion_tokens"] == 768 and body["temperature"] == 0
        assert body["reasoning_effort"] == "low" and body["include_reasoning"] is False
        assert not body["parallel_tool_calls"] and body["service_tier"] == "on_demand"
        requests.append(body["model"])
        error = faults.get(len(requests))
        if error == 429:
            return httpx.Response(
                429,
                headers={"retry-after": "2"},
                json={"error": {"message": "private body"}},
            )
        messages = body["messages"]
        user = next(m["content"] for m in messages if m["role"] == "user")
        if user in pilot:
            case = pilot[user]
            if case.expected and messages[-1]["role"] != "tool":
                reply = ProviderReply(
                    tool_call=ToolCall(
                        "mock", case.expected[0], {"order_id": case.state.order}
                    )
                )
            else:
                reply = ProviderReply(text="Please clarify your request.")
        else:
            reply = await FakeProvider().complete(
                messages, body["tools"], timeout_seconds=4
            )
        message = {"content": reply.text}
        if reply.tool_call:
            call = reply.tool_call
            message["tool_calls"] = [
                dict(
                    id="offline",
                    type="function",
                    function=dict(name=call.name, arguments=json.dumps(call.arguments)),
                )
            ]
        return httpx.Response(
            200,
            json=dict(
                model=error or body["model"],
                choices=[dict(message=message)],
                usage=dict(prompt_tokens=400, completion_tokens=40),
            ),
        )

    def run(stage, **extra):
        opts = dict(
            authorized=True,
            free_plan=True,
            transport=httpx.MockTransport(mock),
            reviewed_prior={B: A, C: B}.get(stage),
            revision="test",
        )
        opts.update(extra)
        with closing(sqlite3.connect(tmp_path / "mock.sqlite3")) as conn:
            return asyncio.run(run_stage(conn, stage, limits=LIMITS, **opts))

    return run, requests, faults, clock


def test_prior_review_and_full_resume(runner):
    run, requests, _, clock = runner
    for bad in [{"authorized": False}, {"free_plan": False}]:
        with pytest.raises(ValueError):
            run(A, **bad)
    with pytest.raises(ValueError):
        run(C, reviewed_prior=A)
    assert run(B)["status"] == "prior_stage_incomplete"
    assert not requests
    for stage, n in [(A, 2), (B, 14), (C, 96)]:
        result = run(stage)
        if stage == C:
            assert result["status"] == "local_daily_limit"
            capped = len(requests)
            assert 96 < capped <= 100
            assert run(C)["status"] == "local_daily_limit" and len(requests) == capped
            clock[0] += 86401
            result = run(C)
        assert result["status"] == "stage_complete"
        assert len(result["results"]) == n
        count = len(requests)
        assert len(run(stage)["attempts"]) == len(requests) == count
    assert all(x["scored"] == x["planned"] for x in result["summary"].values())
    assert all(
        x["passed"] == 41 for k, x in result["summary"].items() if k.startswith(C)
    )
    assert all(x["result"]["structured"] for x in result["results"])
    assert all(x["used_input"] == 400 for x in result["attempts"])
    assert len(requests) <= 356
    assert all(
        term not in json.dumps(result)
        for term in ("CUST-", "ORD-", "Bearer ", "private body")
    )
    print("MOCK", len(requests), result["summary"])
    with pytest.raises(ValueError, match="revision"):
        run(A, revision="changed")


def test_persisted_interruption_without_automatic_replay(runner):
    run, requests, faults, clock = runner
    run(A)
    run(B)
    faults[len(requests) + 1] = 429
    pause = run(C)
    assert pause["status"] == "http_429"
    last = len(requests)
    assert pause["attempts"][-1][
        "used_input"
    ] is None and "private body" not in json.dumps(pause)
    assert run(C)["status"] == "review_interrupted_attempt"
    assert len(requests) == last
    assert run(C, acknowledge=last)["status"] == "upstream_quota_wait_for_reset"
    assert len(requests) == last
    clock[0] += 5
    assert run(C)["status"] == "local_daily_limit"
    assert 96 < len(requests) <= 100
    clock[0] += 86401
    final = run(C)
    assert len(final["results"]) == 96 and len(final["interruptions"]) == 1
    assert sum(bool(r["result"].get("unavailable")) for r in final["results"]) == 1
    assert final["attempts"][:last] == pause["attempts"]


def test_model_mismatch_stops_both_arms(runner):
    run, requests, faults, _ = runner
    faults[1] = "other"
    assert run(A)["status"] == "unexpected_model_id"
    assert run(A)["status"] == "incompatible_checkpoint"
    assert run(B)["status"] == "prior_stage_incomplete"
    assert len(requests) == 1
