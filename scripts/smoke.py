"""Read-only HTTP checks run from the backend container on the Compose network."""

import os

import httpx


def main():
    assert os.getuid() != 0
    with httpx.Client(base_url="http://frontend:8080", trust_env=False, timeout=15) as client:
        assert 'id="root"' in client.get("/").raise_for_status().text
        assert client.get("/health").raise_for_status().json()["status"] == "ok"
        assert client.get("/ready").raise_for_status().json()["ready"]
        prediction = client.post("/api/v1/predict", json={"text": "Where is my order?"})
        assert prediction.raise_for_status().json()["model_version"]
        chat = "/api/v1/agent/chat"
        data = {"text": "Track order ORD-DEMO-1001"}
        assert client.post(chat, json=data).status_code == 401
        for name, password, expected in [
            ("demo-alpha", "AlphaDemo-2026!", "ORDER_FOUND"),
            ("demo-beta", "BetaDemo-2026!", "ORDER_NOT_FOUND"),
        ]:
            login = client.post("/api/v1/auth/demo-login", json={"username": name, "password": password})
            token = login.raise_for_status().json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            profile = client.get("/api/v1/auth/me", headers=headers)
            assert profile.raise_for_status().json()["username"] == name
            reply = client.post(chat, headers=headers, json=data).raise_for_status()
            assert reply.json()["execution_trace"][0]["tool_result_status"] == expected
            override = dict(data, customer_id="CUST-DEMO-ALPHA")
            assert client.post(chat, headers=headers, json=override).status_code == 422
    print("Compose health, model, proxy, authentication and ownership checks passed")


if __name__ == "__main__":
    main()
