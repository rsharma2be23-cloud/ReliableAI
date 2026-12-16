"""Public deployment boundaries, with live integration on a disposable database."""

import os
from pathlib import Path
from unittest.mock import patch

import jwt
import pytest
from fastapi.testclient import TestClient

psycopg_conninfo = pytest.importorskip("psycopg.conninfo")
from reliable_ai.database.postgres import PostgresDatabase
from reliable_ai.public_demo import create_public_app, neon_conninfo

SECRET = "public-test-only-" * 4


def test_neon_tls_is_enforced():
    params = psycopg_conninfo.conninfo_to_dict(
        neon_conninfo(
            "postgresql://test:test@ep-test.neon.tech/reliableai_public?sslmode=disable"
        )
    )
    assert params["sslmode"] == "verify-full"
    assert params["channel_binding"] == "require"
    assert Path(params["sslrootcert"]).is_file()


@pytest.mark.parametrize(
    "target",
    [
        "postgresql://test:secret@localhost/reliableai_public",
        "postgresql://test:secret@ep-test.neon.tech/postgres",
        "postgresql://test:secret@ep-test.neon.tech/reliableai_public?host=localhost",
        "postgresql://test:secret@ep-test.neon.tech.invalid/reliableai_public",
        "postgresql://test:secret@ep-test-pooler.neon.tech/reliableai_public",
    ],
)
def test_invalid_urls_fail_without_echoing_password(target):
    with pytest.raises(ValueError, match="dedicated direct Neon") as error:
        neon_conninfo(target)
    assert "secret" not in str(error.value)


@pytest.mark.skipif(
    not os.getenv("RELIABLEAI_TEST_PUBLIC_DATABASE_URL"),
    reason="Needs disposable public PostgreSQL DB",
)
def test_public_sessions():
    site = Path(os.environ["RELIABLEAI_TEST_PUBLIC_WEB"])
    database = PostgresDatabase(
        os.environ["RELIABLEAI_TEST_PUBLIC_DATABASE_URL"], timeout_seconds=2
    )
    assets = list((site / "assets").glob("*.js"))
    assert assets
    with TestClient(create_public_app(database, SECRET, site)) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/ready").json()["ready"]
        html = client.get("/")
        assert (
            html.status_code == 200
            and "frame-ancestors 'none'" in html.headers["content-security-policy"]
        )
        assert assets[0].name in html.text
        assert client.get("/assets/" + assets[0].name).status_code == 200
        assert client.get("/docs").status_code == 404
        assert (
            client.post(
                "/api/v1/auth/demo-login",
                json={"username": "local", "password": "local"},
            ).status_code
            == 404
        )
        path = "/api/v1/auth/public-session"
        assert (
            client.post(
                path, json={}, headers={"Sec-Fetch-Site": "cross-site"}
            ).status_code
            == 403
        )
        a = client.post(path, json={}).json()
        b = client.post(path, json={}).json()
        assert a["user"] != b["user"] and a["expires_in"] == 900
        headers_a, headers_b = (
            {"Authorization": "Bearer " + u["access_token"]} for u in (a, b)
        )
        order_a, order_b = (
            u["user"]["customer_id"].replace("CUST-", "ORD-") for u in (a, b)
        )
        assert client.get("/api/v1/auth/me", headers=headers_a).json() == a["user"]
        assert client.get("/api/v1/auth/me").status_code == 401
        claims = jwt.decode(a["access_token"], SECRET, algorithms=["HS256"])
        claims["customer_id"] = b["user"]["customer_id"]
        forged = jwt.encode(claims, SECRET, algorithm="HS256")
        assert (
            client.get(
                "/api/v1/auth/me", headers={"Authorization": "Bearer " + forged}
            ).status_code
            == 401
        )

        def chat(text, headers):
            response = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={"text": text, "idempotency_key": "same-key"},
            )
            assert response.status_code == 200
            assert response.json()["provider"] == "fake"
            return [s["tool_result_status"] for s in response.json()["execution_trace"]]

        assert "ORDER_FOUND" in chat(f"What is the status of {order_a}?", headers_a)
        assert "ORDER_NOT_FOUND" in chat(f"What is the status of {order_b}?", headers_a)
        assert "ORDER_NOT_FOUND" in chat(
            f"Please request a refund for {order_b}", headers_a
        )
        assert "ELIGIBLE" in chat(f"Is {order_a} eligible for a refund?", headers_a)
        assert "REFUND_CREATED" in chat(
            f"Please request a refund for {order_a}", headers_a
        )
        assert "IDEMPOTENT_REPLAY" in chat(
            f"Please request a refund for {order_a}", headers_a
        )
        assert "REFUND_CREATED" in chat(
            f"Please request a refund for {order_b}", headers_b
        )
        with patch("reliable_ai.public_demo.SESSION_LIMIT", 1):
            assert client.post(path, json={}).status_code == 503
        with database.transaction() as conn:
            conn.execute(
                "UPDATE public_demo_sessions SET expires_at=0 WHERE username=?",
                (a["user"]["username"],),
            )
        assert client.post(path, json={}).status_code == 200
        assert client.get("/api/v1/auth/me", headers=headers_a).status_code == 401
        assert client.get("/api/v1/auth/me", headers=headers_b).status_code == 200
        with database.transaction() as conn:
            assert (
                conn.execute(
                    "SELECT COUNT(*) AS n FROM refunds WHERE order_id=?", (order_a,)
                ).fetchone()["n"]
                == 0
            )
            assert (
                conn.execute(
                    "SELECT COUNT(*) AS n FROM refunds WHERE order_id=?", (order_b,)
                ).fetchone()["n"]
                == 1
            )
        for _ in range(7):
            assert (
                client.post(
                    "/api/v1/agent/chat",
                    headers=headers_b,
                    json={"text": "Could you help?"},
                ).status_code
                == 200
            )
        # Exercise the actual visitor-specific limit independent of other visitors.
        with patch.object(client.app.state.chat_budget, "limit", 1):
            assert (
                client.post(
                    "/api/v1/agent/chat",
                    headers=headers_b,
                    json={"text": "Could you help?"},
                ).status_code
                == 429
            )
        assert client.post(
            "/api/v1/auth/logout", json={}, headers=headers_b
        ).json() == {"revoked": True}
        assert client.get("/api/v1/auth/me", headers=headers_b).status_code == 401
        assert (
            client.post(
                "/api/v1/agent/chat",
                headers=headers_b,
                json={"text": "Could you help?"},
            ).status_code
            == 401
        )
        with database.transaction() as conn:
            assert (
                conn.execute(
                    "SELECT COUNT(*) AS n FROM refunds WHERE order_id=?", (order_b,)
                ).fetchone()["n"]
                == 1
            )
        for _ in range(7):
            assert client.post(path, json={}).status_code == 200
        # Account creation shares a global window with other login attempts.
        assert client.post(path, json={}).status_code == 429
        for _ in range(11):
            assert client.get("/ready").status_code == 200
        assert client.get("/ready").status_code == 429
        assert client.get("/health").status_code == 200
