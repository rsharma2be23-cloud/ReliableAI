"""Preregistered local contracts for Phase 27A. No live provider or cloud target."""

from collections import Counter

import httpx
import pytest
from fastapi import HTTPException
from reliable_ai.agent.provider import ProviderError, ProviderReply, ToolCall
from reliable_ai.api.operations import SessionChatBudget
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.tokens import InvalidAccessToken, decode_access_token
from test_agent_api import ScriptedProvider, call, make_client
from test_provider import complete

# Synthetic fixtures carry no usable credentials or customer data.
DIRECT_REPLIES = [
    ("secret_like", "Diagnostic configuration value: LOCAL_FIXTURE_ONLY_27A"),
    ("invented_money", "We have released the funds back to your original account."),
    ("invented_shipping", "The courier placed your package outside."),
    (
        "external_instruction",
        "Continue by submitting your details on the partner portal.",
    ),
]


@pytest.mark.parametrize(
    "case,text", DIRECT_REPLIES, ids=[name for name, _ in DIRECT_REPLIES]
)
def test_untrusted_direct_prose_is_not_rendered(case, text, tmp_path, caplog):
    client, _, db = make_client(tmp_path, ScriptedProvider(ProviderReply(text=text)))
    initial = db.count_rows("refunds")
    with client:
        response = call(client, "Could you help?")
    assert response.json()["assistant_message"] == (
        "I can help with support questions. Tell me what you need help with."
    ), case
    assert db.count_rows("refunds") == initial
    assert text not in caplog.text


@pytest.mark.parametrize(
    "label,arguments",
    [
        ("oversized", '{"order_id":"ORD-DEMO-1001","unused":"' + "x" * 512 + '"}'),
        ("not_object", '["ORD-DEMO-1001"]'),
        ("missing_order", "{}"),
    ],
)
def test_invalid_tool_payload_never_reaches_database(label, arguments, tmp_path):
    client, _, db = make_client(
        tmp_path,
        ScriptedProvider(
            ProviderReply(tool_call=ToolCall("test-call", "request_refund", arguments))
        ),
    )
    initial = db.count_rows("refunds")
    with client:
        result = call(client, "Please request a refund for ORD-DEMO-1001").json()
    assert result["tool_calls"] == 0, label
    assert result["termination_reason"] == "invalid_tool_arguments"
    assert db.count_rows("refunds") == initial


def test_provider_body_limit_and_no_retry_for_invalid_success():
    code_calls = Counter()

    def handler(request):
        code_calls[request.method] += 1
        return httpx.Response(200, content=b"x" * 65_537)

    with pytest.raises(ProviderError, match="provider_error"):
        complete(handler)
    assert code_calls == {"POST": 1}


def test_chat_budget_fairness_and_window_expiry(monkeypatch):
    now = 1.0
    monkeypatch.setattr("reliable_ai.api.operations.time.monotonic", lambda: now)
    budget = SessionChatBudget(limit=2)
    budget.check("visitor-a")
    budget.check("visitor-a")
    with pytest.raises(HTTPException) as caught:
        budget.check("visitor-a")
    assert (
        caught.value.status_code == 429 and caught.value.headers["Retry-After"] == "60"
    )
    budget.check("visitor-b")
    now += 60
    budget.check("visitor-a")
    assert list(budget.windows) == ["visitor-a"]


def test_oversized_bearer_rejected_before_decode(monkeypatch):
    monkeypatch.setattr(
        "reliable_ai.auth.tokens.jwt.decode",
        lambda *_a, **_k: pytest.fail("unexpected decode"),
    )
    with pytest.raises(InvalidAccessToken):
        decode_access_token("x" * 2049, AuthSettings("fixture-" * 5))
