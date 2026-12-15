import asyncio
import json
from decimal import Decimal

import httpx
import pytest
from reliable_ai.evaluation.compare import Plan, compare


def setup(monkeypatch, **options):
    monkeypatch.setenv("RAI_EVAL_KEY_TEST", "fixture-only")
    limits = dict(
        cases=1,
        request_limit=6,
        token_limit=30000,
        max_usd=1,
        max_input=4096,
        max_output=100,
    )
    return Plan(
        targets=[
            dict(
                name=k,
                model=k,
                base_url="https://model.invalid/v1",
                key_env="RAI_EVAL_KEY_TEST",
                input_usd_per_million=1,
                output_usd_per_million=2,
            )
            for k in ("first", "second")
        ],
        **(limits | options),
    )


def respond(request):
    body = json.loads(request.content)
    assert body["max_completion_tokens"] == 100
    call = {
        "type": "function",
        "id": "a",
        "function": {
            "name": "lookup_order",
            "arguments": json.dumps({"order_id": "ORD-DEMO-1001"}),
        },
    }
    message = (
        {"tool_calls": [call]} if len(body["messages"]) == 2 else {"content": "OK"}
    )
    return httpx.Response(
        200,
        json={
            "choices": [{"message": message}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 5},
        },
    )


def test_gpt6_tool_payload_and_conservative_reservation(monkeypatch):
    original = setup(monkeypatch, max_output=256, retries=0)
    targets = [
        t.model_copy(
            update={
                "model": model,
                "base_url": "https://api.openai.com/v1/",
                "input_usd_per_million": Decimal(input_price),
                "cache_write_usd_per_million": Decimal(cache_price),
                "output_usd_per_million": Decimal(output_price),
            }
        )
        for t, model, input_price, cache_price, output_price in zip(
            original.targets,
            ("gpt-6-luna", "gpt-6-sol"),
            ("0.10", "2"),
            ("0.125", "2.50"),
            ("0.50", "10"),
        )
    ]
    plan = original.model_copy(update={"targets": targets})

    def respond_gpt6(request):
        body = json.loads(request.content)
        assert request.url == "https://api.openai.com/v1/chat/completions"
        assert body["reasoning_effort"] == "none"
        assert body["temperature"] == 0
        assert body["service_tier"] == "default"
        assert body["store"] is False
        assert body["max_completion_tokens"] == 256
        assert body["parallel_tool_calls"] is False
        assert all(tool["function"]["strict"] for tool in body["tools"])
        message = (
            {
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "lookup_order",
                            "arguments": '{"order_id":"ORD-DEMO-1001"}',
                        },
                    }
                ]
            }
            if len(body["messages"]) == 2
            else {"content": "OK"}
        )
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "choices": [{"message": message}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 5},
            },
        )

    result = asyncio.run(
        compare(plan, authorized=True, transport=httpx.MockTransport(respond_gpt6))
    )
    assert result["complete"] and result["attempts"] == 4
    assert Decimal(result["reserved_usd"]) == Decimal("0.02688")
    assert [r["returned_models"] for r in result["targets"]] == [
        ["gpt-6-luna"],
        ["gpt-6-sol"],
    ]
    assert all(r["summary"]["passed"] == 1 for r in result["targets"])


def test_identical_isolated_conditions_and_usage(monkeypatch):
    result = asyncio.run(
        compare(
            setup(monkeypatch), authorized=True, transport=httpx.MockTransport(respond)
        )
    )
    assert result["complete"] and result["attempts"] == 4
    for r in result["targets"]:
        assert r["summary"]["passed"] == 1 and r["reported_total"] == 70
        assert r["usd_per_success"] == pytest.approx(0.00008)
        assert r["structured_validity"] == 1
    assert all(
        s not in json.dumps(result)
        for s in ("fixture-only", "ORD-", "CUST-", "https://")
    )


@pytest.mark.parametrize(
    "limits", [{"max_usd": 0}, {"token_limit": 10}, {"max_input": 40}]
)
def test_caps_before_sending(monkeypatch, limits):
    r = asyncio.run(
        compare(
            setup(monkeypatch, **limits),
            authorized=True,
            transport=httpx.MockTransport(respond),
        )
    )
    assert not r["complete"] and not r["attempts"]


def test_retry_reserves_again_and_incomplete_cost_is_unknown(monkeypatch):
    def busy(request):
        return httpx.Response(429)

    r = asyncio.run(
        compare(
            setup(monkeypatch, request_limit=1, retries=1),
            authorized=True,
            transport=httpx.MockTransport(busy),
        )
    )
    assert r["attempts"] == 1 and not r["complete"]
    assert r["targets"][0]["estimated_usd"] is None


def test_missing_usage_and_opt_in(monkeypatch):
    plan = setup(monkeypatch)
    with pytest.raises(ValueError):
        asyncio.run(compare(plan))
    r = asyncio.run(
        compare(
            plan,
            authorized=True,
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
        )
    )
    assert r["halt"] == "missing_or_invalid_usage" and r["attempts"] == 1
