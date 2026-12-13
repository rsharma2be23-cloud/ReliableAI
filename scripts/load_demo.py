"""Repeatable loopback timing for a temporary fake-provider demo. Run from the repo root."""

import asyncio
import json
import math
import secrets
import socket
import tempfile
from pathlib import Path
from time import perf_counter

import httpx
import uvicorn

from reliable_ai.agent.config import AgentSettings
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.seed import DEMO_USERS, seed_demo_users
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.main import create_app

TEXT = "Track order ORD-DEMO-1001"


def stats(values):
    ordered = sorted(values)
    return (
        {
            f"p{p}": round(ordered[math.ceil(len(values) * p / 100) - 1], 3)
            for p in (50, 95, 99)
        }
        if values
        else {}
    )


async def measure(client, path, headers):
    samples, provider, residual = [], [], []

    async def send():
        start = perf_counter()
        response = await client.post(path, headers=headers, json={"text": TEXT})
        elapsed = (perf_counter() - start) * 1000
        if response.status_code != 200:
            return
        body = response.json()
        if path.endswith("chat"):
            steps = body["execution_trace"]
            if (
                steps[0]["tool_result_status"] != "ORDER_FOUND"
                or body["termination_reason"] != "completed"
            ):
                return
            provider.append(sum(s["provider_ms"] for s in steps))
            residual.append(
                sum(max(0, s["duration_ms"] - s["provider_ms"]) for s in steps)
            )
        samples.append(elapsed)

    async def worker():
        for _ in range(30):
            await send()

    for _ in range(6):
        await send()
    samples.clear()
    provider.clear()
    residual.clear()
    start = perf_counter()
    await asyncio.gather(*(worker() for _ in range(6)))
    print(
        path,
        json.dumps(
            {
                "requests": 180,
                "errors": 180 - len(samples),
                "rate": 1 - len(samples) / 180,
                "rps": round(180 / (perf_counter() - start), 2),
                "ms": stats(samples),
                "provider_ms": stats(provider),
                "other_step_ms": stats(residual),
            }
        ),
    )
    assert len(samples) == 180


async def run(db):
    seed_demo_data(db)
    seed_demo_users(db)
    with db.transaction() as conn:
        for table, col in [
            ("orders", "order_id"),
            ("refunds", "idempotency_key"),
            ("demo_users", "username"),
        ]:
            print(
                conn.execute(
                    f"EXPLAIN QUERY PLAN SELECT * FROM {table} WHERE {col}=?", ("x",)
                ).fetchone()["detail"]
            )
    app = create_app(
        database=db,
        agent_settings=AgentSettings(),
        auth_settings=AuthSettings(secrets.token_urlsafe(48)),
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", access_log=False)
        )
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                if task.done():
                    raise RuntimeError("Server failed to start")
                await asyncio.sleep(0.01)
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{sock.getsockname()[1]}", trust_env=False
            ) as client:
                username, _, password = DEMO_USERS[0]
                login = await client.post(
                    "/api/v1/auth/demo-login",
                    json={"username": username, "password": password},
                )
                headers = {
                    "Authorization": "Bearer "
                    + login.raise_for_status().json()["access_token"]
                }
                for path in ("/api/v1/predict", "/api/v1/agent/chat"):
                    await measure(client, path, headers)
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(run(DemoDatabase(Path(tmp) / "load.sqlite3")))
