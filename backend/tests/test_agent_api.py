import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider, ProviderError, ProviderReply, ToolCall
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.seed import seed_demo_users
from reliable_ai.api.settings import ApiSettings
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.main import create_app


class FixtureModel:
    classes_ = ["track_order", "refund"]

    def predict(self, texts):
        return ["track_order" for _ in texts]

    def predict_proba(self, texts):
        return [[0.9, 0.1] for _ in texts]


class ScriptedProvider:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.messages_seen = []

    async def complete(self, messages, tools, *, timeout_seconds):
        self.messages_seen.append((list(messages), list(tools), timeout_seconds))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        if callable(response):
            return await response(messages, tools, timeout_seconds=timeout_seconds)
        return response


class RecordingFakeProvider(FakeProvider):
    def __init__(self):
        self.messages_seen = []

    async def complete(self, messages, tools, *, timeout_seconds):
        self.messages_seen.append((list(messages), list(tools), timeout_seconds))
        return await super().complete(messages, tools, timeout_seconds=timeout_seconds)


def make_client(tmp_path, provider=None, *, settings=None, database=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    model_path = tmp_path / "model.joblib"
    metadata_path = tmp_path / "metadata.json"
    model_path.write_bytes(b"fixture")
    metadata_path.write_text(
        json.dumps(
            {
                "class_mapping": {
                    "intent_to_label": {"track_order": 0, "refund": 1},
                    "label_to_intent": {"0": "track_order", "1": "refund"},
                }
            }
        ),
        encoding="utf-8",
    )
    local_database = database or DemoDatabase(tmp_path / "orders.sqlite3")
    if database is None:
        seed_demo_data(local_database)
    seed_demo_users(local_database)
    configured_provider = provider or RecordingFakeProvider()
    app = create_app(
        ApiSettings(model_path=model_path, metadata_path=metadata_path),
        model_loader=lambda _path: FixtureModel(),
        agent_settings=settings or AgentSettings(),
        auth_settings=AuthSettings(signing_secret="test-signing-secret-that-is-long-enough"),
        provider_factory=lambda _settings: configured_provider,
        database=local_database,
    )
    return TestClient(app), configured_provider, local_database


def call(client, text, customer_id="CUST-DEMO-ALPHA", **extra):
    username = {
        "CUST-DEMO-ALPHA": "demo-alpha",
        "CUST-DEMO-BETA": "demo-beta",
    }[customer_id]
    password = "AlphaDemo-2026!" if username == "demo-alpha" else "BetaDemo-2026!"
    login = client.post(
        "/api/v1/auth/demo-login",
        json={"username": username, "password": password},
    )
    assert login.status_code == 200
    return client.post(
        "/api/v1/agent/chat",
        json={"text": text, **extra},
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )


def test_fake_provider_answers_directly_without_tool_calls(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        response = call(client, "hello")

    assert response.status_code == 200
    body = response.json()
    assert body["predicted_intent"] == "track_order"
    assert body["confidence"] == 0.9
    assert body["tool_calls"] == 0
    assert body["termination_reason"] == "completed"
    assert body["assistant_message"] == "I can help with support questions. Tell me what you need help with."


def test_fake_provider_selects_order_lookup_and_returns_grounded_result(tmp_path):
    client, provider, _ = make_client(tmp_path)
    with client:
        response = call(client, "What is the status of ORD-DEMO-1001?")

    body = response.json()
    assert response.status_code == 200
    assert body["assistant_message"] == (
        "Order ORD-DEMO-1001 is delivered. The recorded total is USD 49.99."
    )
    assert body["agent_steps"] == 2
    assert body["tool_calls"] == 1
    assert body["termination_reason"] == "completed"
    assert body["execution_trace"][0]["tool_name"] == "lookup_order"
    assert body["execution_trace"][0]["validated_arguments"] == {
        "order_id": "[REDACTED]"
    }
    assert "CUST-DEMO-ALPHA" not in response.text
    assert "track_order" in provider.messages_seen[0][0][0]["content"]
    assert provider.messages_seen[1][0][-1]["role"] == "tool"


def test_fake_provider_checks_eligibility_without_creating_refund(tmp_path):
    client, _, database = make_client(tmp_path)
    with client:
        response = call(client, "Is ORD-DEMO-1001 eligible for a refund?")

    body = response.json()
    assert body["execution_trace"][0]["tool_name"] == "check_refund_eligibility"
    assert "eligible for a simulated refund" in body["assistant_message"]
    assert database.count_rows("refunds") == 1


def test_fake_provider_requests_only_a_simulated_refund(tmp_path):
    client, _, database = make_client(tmp_path)
    with client:
        response = call(
            client,
            "Please request a refund for ORD-DEMO-1001",
            idempotency_key="api-refund-test-1001",
        )

    body = response.json()
    assert response.status_code == 200
    assert body["execution_trace"][0]["tool_name"] == "request_refund"
    assert body["termination_reason"] == "completed"
    assert "simulated refund was recorded" in body["assistant_message"]
    assert "no money was transferred" in body["assistant_message"]
    assert body["tool_calls"] == 1
    assert database.count_rows("refunds") == 2


@pytest.mark.parametrize(
    "arguments",
    [
        {"order_id": "ORD/1001"},
        {"order_id": "ORD-DEMO-1001", "customer_id": "CUST-DEMO-ALPHA"},
        "not-json",
    ],
)
def test_invalid_model_tool_arguments_are_rejected(tmp_path, arguments):
    provider = ScriptedProvider(
        ProviderReply(tool_call=ToolCall("call-1", "lookup_order", arguments))
    )
    client, _, database = make_client(tmp_path, provider)
    with client:
        response = call(client, "Check order ORD-DEMO-1001")

    assert response.status_code == 200
    assert response.json()["termination_reason"] == "invalid_tool_arguments"
    assert response.json()["tool_calls"] == 0
    assert database.count_rows("orders") == 5


def test_unknown_tool_is_rejected_without_execution(tmp_path):
    provider = ScriptedProvider(
        ProviderReply(tool_call=ToolCall("call-1", "run_sql", {"query": "SELECT 1"}))
    )
    client, _, database = make_client(tmp_path, provider)
    with client:
        response = call(client, "Look up ORD-DEMO-1001")

    assert response.json()["termination_reason"] == "unknown_tool"
    assert response.json()["tool_calls"] == 0
    assert response.json()["execution_trace"][0]["tool_result_status"] == "rejected_unknown_tool"
    assert database.count_rows("refunds") == 1


def test_tool_call_limit_stops_before_execution(tmp_path):
    provider = ScriptedProvider(
        ProviderReply(
            tool_call=ToolCall("call-1", "lookup_order", {"order_id": "ORD-DEMO-1001"})
        )
    )
    client, _, database = make_client(
        tmp_path, provider, settings=AgentSettings(max_tool_calls=0)
    )
    with client:
        response = call(client, "Look up ORD-DEMO-1001")

    assert response.json()["termination_reason"] == "max_tool_calls"
    assert response.json()["tool_calls"] == 0
    assert response.json()["execution_trace"][0]["tool_result_status"] == "not_executed_limit"
    assert database.count_rows("refunds") == 1


def test_agent_step_limit_returns_grounded_result_after_tool_call(tmp_path):
    provider = ScriptedProvider(
        ProviderReply(
            tool_call=ToolCall("call-1", "lookup_order", {"order_id": "ORD-DEMO-1001"})
        )
    )
    client, _, _ = make_client(tmp_path, provider, settings=AgentSettings(max_steps=1))
    with client:
        response = call(client, "Look up ORD-DEMO-1001")

    body = response.json()
    assert body["termination_reason"] == "max_steps"
    assert body["agent_steps"] == 1
    assert body["tool_calls"] == 1
    assert "is delivered" in body["assistant_message"]
    assert body["execution_trace"][0]["termination_reason"] == "max_steps"


def test_repeated_identical_tool_call_is_detected_and_trace_is_ordered(tmp_path):
    repeated = ProviderReply(
        tool_call=ToolCall("call-1", "lookup_order", {"order_id": "ORD-DEMO-1001"})
    )
    provider = ScriptedProvider(repeated, repeated)
    client, _, _ = make_client(tmp_path, provider)
    with client:
        response = call(client, "Look up ORD-DEMO-1001")

    body = response.json()
    assert body["termination_reason"] == "repeated_tool_call"
    assert body["agent_steps"] == 2
    assert body["tool_calls"] == 1
    assert [entry["step_number"] for entry in body["execution_trace"]] == [1, 2]
    assert body["execution_trace"][1]["termination_reason"] == "repeated_tool_call"
    assert "is delivered" in body["assistant_message"]


def test_provider_failure_returns_safe_message(tmp_path):
    provider = ScriptedProvider(ProviderError("provider_error"))
    client, _, _ = make_client(tmp_path, provider)
    with client:
        response = call(client, "Can you help?")

    body = response.json()
    assert body["termination_reason"] == "provider_error"
    assert body["assistant_message"] == "I couldn't safely complete that request. Please try again."


def test_rate_limit_and_malformed_provider_responses_are_safe(tmp_path):
    provider = ScriptedProvider(ProviderError("provider_rate_limited"))
    client, _, _ = make_client(tmp_path, provider)
    with client:
        response = call(client, "Can you help?")
    assert response.json()["termination_reason"] == "provider_rate_limited"

    malformed = ScriptedProvider(None)
    client, _, _ = make_client(tmp_path / "malformed", malformed)
    with client:
        response = call(client, "Can you help?")
    assert response.status_code == 200
    assert response.json()["termination_reason"] == "provider_error"
    assert "NoneType" not in response.text


def test_direct_provider_cannot_claim_refund_success_without_tool(tmp_path):
    provider = ScriptedProvider(ProviderReply(text="Your refund has been processed successfully."))
    client, _, _ = make_client(tmp_path, provider)
    with client:
        response = call(client, "Hello")
    assert response.json()["assistant_message"] == (
        "I can't confirm a refund without checking the order. Please provide the order ID."
    )


def test_tool_runtime_failure_is_sanitized_and_not_reported_as_success(tmp_path, monkeypatch):
    import reliable_ai.agent.service as service_module

    def failed_tool(*_args, **_kwargs):
        raise RuntimeError("private SQL and filesystem detail")

    monkeypatch.setattr(service_module, "request_refund", failed_tool)
    client, _, _ = make_client(tmp_path)
    with client:
        response = call(
            client,
            "Please request a refund for ORD-DEMO-1001",
            idempotency_key="tool-error-case",
        )
    body = response.json()
    assert "couldn't complete the simulated refund request" in body["assistant_message"]
    assert "created" not in body["assistant_message"].lower()
    assert "private SQL" not in response.text


def test_delayed_refund_reports_unknown_outcome_and_replays_safely(tmp_path, monkeypatch):
    from threading import Event
    from reliable_ai.agent import service

    release, completed = Event(), Event()
    original = service.request_refund

    def delayed(request, database):
        release.wait(timeout=3)
        result = original(request, database)
        completed.set()
        return result

    monkeypatch.setattr(service, "request_refund", delayed)
    client, _, db = make_client(tmp_path, settings=AgentSettings(request_timeout_seconds=0.25))
    text = "Request a refund for ORD-DEMO-1001"
    with client:
        try:
            response = call(client, text, idempotency_key="slow-demo").json()
            assert response["termination_reason"] == "request_timeout"
            assert response["execution_trace"][-1]["tool_name"] == "request_refund"
            assert response["tool_calls"] == 1 and "unknown" in response["assistant_message"]
            assert not completed.is_set()
            assert client.get("/health").status_code == 200
        finally:
            release.set()
        assert completed.wait(timeout=3)
        retry = call(client, text, idempotency_key="slow-demo").json()
        assert retry["execution_trace"][0]["tool_result_status"] == "IDEMPOTENT_REPLAY"
        assert db.count_rows("refunds") == 2


def test_request_timeout_returns_safe_termination(tmp_path):
    async def slow_provider(_messages, _tools, *, timeout_seconds):
        del timeout_seconds
        await asyncio.sleep(0.25)
        return ProviderReply(text="too late")

    provider = ScriptedProvider(slow_provider)
    client, _, _ = make_client(
        tmp_path,
        provider,
        settings=AgentSettings(request_timeout_seconds=0.1),
    )
    with client:
        response = call(client, "Can you help?")

    body = response.json()
    assert body["termination_reason"] == "request_timeout"
    assert body["execution_trace"][-1]["termination_reason"] == "request_timeout"
    assert "too late" not in body["assistant_message"]


def test_tool_failure_cannot_be_reported_as_success(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        response = call(
            client,
            "Please request a refund for ORD-DEMO-1003",
            idempotency_key="failed-refund-request",
        )

    body = response.json()
    assert body["termination_reason"] == "completed"
    assert "no refund was created" in body["assistant_message"]
    assert "refund was recorded" not in body["assistant_message"]


def test_agent_tool_cannot_bypass_order_ownership(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        response = call(
            client,
            "What is the status of ORD-DEMO-1001?",
            customer_id="CUST-DEMO-BETA",
        )

    body = response.json()
    assert body["termination_reason"] == "completed"
    assert body["assistant_message"] == "I couldn't find that order for this customer."
    assert "delivered" not in body["assistant_message"]


def test_agent_request_validation_is_strict(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        login = client.post(
            "/api/v1/auth/demo-login",
            json={"username": "demo-alpha", "password": "AlphaDemo-2026!"},
        )
        response = client.post(
            "/api/v1/agent/chat",
            json={"text": "", "customer_id": "CUST-DEMO-ALPHA"},
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        )
    assert response.status_code == 422
    assert "CUST-DEMO-ALPHA" not in response.text


def test_missing_api_key_selects_fake_provider(monkeypatch):
    monkeypatch.setenv("RELIABLEAI_LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings = AgentSettings.from_environment()
    assert settings.provider == "fake"
