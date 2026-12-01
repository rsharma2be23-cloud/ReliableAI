"""Offline tests for demo authentication and trusted agent identity."""

from datetime import datetime, timedelta, timezone
import json

import jwt
from fastapi.testclient import TestClient

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider, ProviderReply, ToolCall
from reliable_ai.api.settings import ApiSettings
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.passwords import hash_password, verify_password
from reliable_ai.auth.seed import DEMO_USERS, seed_demo_users
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.main import create_app

AUTH_SETTINGS = AuthSettings(signing_secret="auth-test-signing-secret-at-least-32-bytes")


class FixtureModel:
    classes_ = ["track_order", "refund"]

    def predict(self, _texts):
        return ["track_order"]

    def predict_proba(self, _texts):
        return [[0.9, 0.1]]


class FixedProvider:
    def __init__(self, reply):
        self.reply = reply

    async def complete(self, _messages, _tools, *, timeout_seconds):
        del timeout_seconds
        return self.reply


def make_auth_client(tmp_path, provider=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    model_path = tmp_path / "model.joblib"
    metadata_path = tmp_path / "metadata.json"
    model_path.write_bytes(b"fixture")
    metadata_path.write_text(json.dumps({
        "class_mapping": {
            "intent_to_label": {"track_order": 0, "refund": 1},
            "label_to_intent": {"0": "track_order", "1": "refund"},
        }
    }), encoding="utf-8")
    database = DemoDatabase(tmp_path / "auth.sqlite3")
    seed_demo_data(database)
    seed_demo_users(database)
    configured_provider = provider or FakeProvider()
    app = create_app(
        ApiSettings(model_path=model_path, metadata_path=metadata_path),
        model_loader=lambda _path: FixtureModel(),
        agent_settings=AgentSettings(),
        auth_settings=AUTH_SETTINGS,
        provider_factory=lambda _settings: configured_provider,
        database=database,
    )
    return TestClient(app), database


def login(client, username="demo-alpha", password="AlphaDemo-2026!"):
    return client.post(
        "/api/v1/auth/demo-login",
        json={"username": username, "password": password},
    )


def chat(client, token, text, *, key="auth-test-key", extra=None):
    body = {"text": text, "idempotency_key": key}
    if extra:
        body.update(extra)
    return client.post(
        "/api/v1/agent/chat",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    )


def test_seeded_passwords_are_hashed_and_seeding_is_idempotent(tmp_path):
    database = DemoDatabase(tmp_path / "users.sqlite3")
    first = seed_demo_users(database)
    second = seed_demo_users(database)

    assert first.users_inserted == 2
    assert second.users_inserted == 0
    for username, customer_id, password in DEMO_USERS:
        record = database.get_auth_user(username)
        assert record is not None
        assert record["customer_id"] == customer_id
        assert record["password_hash"] != password
        assert record["password_hash"].startswith("$argon2id$")
        assert verify_password(password, record["password_hash"])
        assert not verify_password("incorrect", record["password_hash"])


def test_login_returns_safe_profile_and_current_user_requires_token(tmp_path):
    client, _ = make_auth_client(tmp_path)
    with client:
        response = login(client)
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["expires_in"] == 1800
        assert body["user"] == {"username": "demo-alpha", "customer_id": "CUST-DEMO-ALPHA"}
        assert "password" not in response.text
        assert "password_hash" not in response.text

        current = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        missing = client.get("/api/v1/auth/me")
    assert current.status_code == 200
    assert current.json() == body["user"]
    assert missing.status_code == 401


def test_invalid_credentials_use_same_safe_error(tmp_path):
    client, _ = make_auth_client(tmp_path)
    with client:
        wrong = login(client, password="wrong password")
        unknown = login(client, username="not-a-demo-user", password="wrong password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid username or password"}


def test_invalid_and_expired_tokens_are_rejected(tmp_path):
    client, _ = make_auth_client(tmp_path)
    expired = jwt.encode(
        {
            "sub": "demo-alpha",
            "customer_id": "CUST-DEMO-ALPHA",
            "iat": datetime.now(timezone.utc) - timedelta(hours=1),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        AUTH_SETTINGS.signing_secret,
        algorithm="HS256",
    )
    with client:
        invalid = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"})
        expired_response = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}
        )
        other_secret = jwt.encode(
            {
                "sub": "demo-alpha",
                "customer_id": "CUST-DEMO-ALPHA",
                "iat": datetime.now(timezone.utc),
                "exp": datetime.now(timezone.utc) + timedelta(minutes=3),
            },
            "a-different-signing-secret-that-is-long-enough",
            algorithm="HS256",
        )
        bad_signature = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {other_secret}"}
        )
    assert invalid.status_code == expired_response.status_code == bad_signature.status_code == 401
    assert invalid.json() == expired_response.json() == bad_signature.json()


def test_agent_requires_token_and_rejects_client_customer_override(tmp_path):
    client, _ = make_auth_client(tmp_path)
    with client:
        unauthenticated = client.post("/api/v1/agent/chat", json={"text": "Look up ORD-DEMO-1001"})
        token = login(client).json()["access_token"]
        overridden = chat(
            client,
            token,
            "Look up ORD-DEMO-1002",
            extra={"customer_id": "CUST-DEMO-BETA"},
        )
    assert unauthenticated.status_code == 401
    assert overridden.status_code == 422


def test_customer_a_cannot_lookup_or_refund_customer_b_order(tmp_path):
    client, database = make_auth_client(tmp_path)
    with client:
        token = login(client).json()["access_token"]
        lookup = chat(client, token, "What is the status of ORD-DEMO-1002?", key="cross-lookup")
        refund = chat(client, token, "Please request a refund for ORD-DEMO-1002", key="cross-refund")
    assert lookup.status_code == refund.status_code == 200
    assert lookup.json()["execution_trace"][0]["tool_result_status"] == "ORDER_NOT_FOUND"
    assert refund.json()["execution_trace"][0]["tool_result_status"] == "ORDER_NOT_FOUND"
    assert "couldn't find" in lookup.json()["assistant_message"]
    assert "couldn't find that order" in refund.json()["assistant_message"]
    assert "refund was recorded" not in refund.json()["assistant_message"]
    assert database.count_rows("refunds") == 1


def test_llm_tool_arguments_cannot_override_token_identity(tmp_path):
    provider = FixedProvider(ProviderReply(tool_call=ToolCall(
        call_id="call-1",
        name="lookup_order",
        arguments={"order_id": "ORD-DEMO-1002", "customer_id": "CUST-DEMO-BETA"},
    )))
    client, _ = make_auth_client(tmp_path, provider)
    with client:
        token = login(client).json()["access_token"]
        response = chat(client, token, "Look up ORD-DEMO-1002", key="llm-identity")
    assert response.status_code == 200
    assert response.json()["termination_reason"] == "invalid_tool_arguments"
    assert response.json()["execution_trace"][0]["tool_result_status"] == "rejected_invalid_arguments"


def test_authenticated_refund_idempotency_is_preserved(tmp_path):
    client, database = make_auth_client(tmp_path)
    with client:
        token = login(client).json()["access_token"]
        first = chat(client, token, "Please request a refund for ORD-DEMO-1001", key="same-refund-key")
        second = chat(client, token, "Please request a refund for ORD-DEMO-1001", key="same-refund-key")
    assert first.json()["execution_trace"][0]["tool_result_status"] == "REFUND_CREATED"
    assert second.json()["execution_trace"][0]["tool_result_status"] == "IDEMPOTENT_REPLAY"
    assert database.count_rows("refunds") == 2
