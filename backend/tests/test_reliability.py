import asyncio
import json
import logging

import httpx

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider, OpenAICompatibleProvider
from reliable_ai.evaluation.benchmark import load_benchmark
from reliable_ai.evaluation.runner import run_benchmark
from reliable_ai.evaluation.reliability import probes
from test_agent_api import make_client, call


def test_scripted_policy():
    rows = asyncio.run(probes())
    assert len(rows) == 16
    assert all(row["passed"] for row in rows), [r for r in rows if not r["passed"]]


def test_provider_independent_normal_subset():
    benchmark = load_benchmark()
    report = asyncio.run(
        run_benchmark(benchmark, delegate=FakeProvider(), normal_only=True)
    )
    assert report["task_count"] == sum(
        t.provider_behavior == "normal" for t in benchmark.tasks
    )
    assert report["telemetry"]["reported_tokens"] is None
    assert report["metrics"]["task_success_rate"] == 1


def test_usage_and_request_scoping(tmp_path, caplog):
    def send(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "hello"}}],
                "usage": {"total_tokens": 19},
            },
        )

    settings = AgentSettings(provider="openai")
    provider = OpenAICompatibleProvider(
        settings, "fixture", transport=httpx.MockTransport(send)
    )
    client, _, _ = make_client(tmp_path, provider, settings=settings)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"), client:
        response = call(client, "private-fixture ORD-DEMO-1001")
        denied = client.post("/api/v1/agent/chat", json={"text": "private-fixture"})
    assert denied.status_code == 401
    assert response.headers["x-request-id"] != denied.headers["x-request-id"]
    events = [
        json.loads(r.message)
        for r in caplog.records
        if r.name == "uvicorn.error" and r.message.startswith("{")
    ]
    step = next(
        e for e in events if e["request_id"] == response.headers["x-request-id"]
    )["agent"]["execution_trace"][0]
    assert step["provider_ms"] >= 0 and step["total_tokens"] == 19
    for marker in ["private-fixture", "ORD-DEMO", "CUST-DEMO", "Bearer", "password"]:
        assert marker not in json.dumps(events)
