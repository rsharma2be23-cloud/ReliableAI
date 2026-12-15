"""Repeated isolated HTTP trials with a configurable asyncio worker pool."""

import argparse
import asyncio
import json
import os
import platform
import secrets
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time

import httpx
import uvicorn
from load_demo import TEXT, stats
from reliable_ai.agent.config import AgentSettings
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.seed import DEMO_USERS, seed_demo_users
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.main import create_app


class MeasuredExecutor(ThreadPoolExecutor):
    def __init__(self, workers):
        super().__init__(max_workers=workers)
        self.queue_ms = []
        self.worker_ms = []

    def submit(self, fn, /, *args, **kwargs):
        submitted = perf_counter()

        def invoke():
            started = perf_counter()
            self.queue_ms.append((started - submitted) * 1000)
            try:
                return fn(*args, **kwargs)
            finally:
                self.worker_ms.append((perf_counter() - started) * 1000)

        return super().submit(invoke)


async def trial(directory, clients, workers, count):
    loop = asyncio.get_running_loop()
    executor = MeasuredExecutor(workers)
    loop.set_default_executor(executor)
    db = DemoDatabase(directory / "load.sqlite3")
    seed_demo_data(db)
    seed_demo_users(db)
    app = create_app(
        database=db,
        agent_settings=AgentSettings(),
        auth_settings=AuthSettings(secrets.token_urlsafe(48)),
    )
    rows = {}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", access_log=False)
        )
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("Isolated HTTP server failed to start")
                await asyncio.sleep(0.01)
            service = app.state.intent_model
            predict = service.predict
            inference = []

            def timed(text):
                start = perf_counter()
                try:
                    return predict(text)
                finally:
                    inference.append((perf_counter() - start) * 1000)

            service.predict = timed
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
                for endpoint in ("predict", "agent/chat"):
                    samples = []

                    async def send(text):
                        start = perf_counter()
                        reply = await client.post(
                            f"/api/v1/{endpoint}", headers=headers, json={"text": text}
                        )
                        row = {
                            "ms": (perf_counter() - start) * 1000,
                            "status": reply.status_code,
                        }
                        if reply.status_code == 200:
                            body = reply.json()
                            row.update(low_confidence=body["requires_fallback"])
                            if endpoint == "agent/chat":
                                trace = body["execution_trace"]
                                row.update(
                                    steps=body["agent_steps"],
                                    tools=body["tool_calls"],
                                    retries=body["provider_retries"],
                                    stop=body["termination_reason"],
                                    fallback=body["fallback_reason"],
                                    provider_ms=sum(
                                        step["provider_ms"] or 0 for step in trace
                                    ),
                                    tool_step_ms=trace[0]["duration_ms"],
                                    tool_status=trace[0]["tool_result_status"],
                                )
                        return row

                    async def batch(n):
                        # Each worker owns a disjoint index range and sends sequentially.
                        async def worker(offset):
                            for i in range(offset, n, clients):
                                samples.append(await send(TEXT))

                        await asyncio.gather(*(worker(i) for i in range(clients)))

                    await batch(clients)
                    samples.clear()
                    inference.clear()
                    executor.queue_ms.clear()
                    executor.worker_ms.clear()
                    start, cpu = perf_counter(), process_time()
                    await batch(count)
                    elapsed, consumed_cpu = perf_counter() - start, process_time() - cpu
                    valid = [
                        row
                        for row in samples
                        if row["status"] == 200
                        and (
                            endpoint == "predict"
                            or (
                                row["tool_status"] == "ORDER_FOUND"
                                and row["stop"] == "completed"
                                and row["steps"] == 2
                                and row["tools"] == 1
                                and row["fallback"] is None
                            )
                        )
                    ]
                    rows[endpoint] = {
                        "n": count,
                        "errors": count - len(valid),
                        "rps": len(valid) / elapsed,
                        "ms": stats([row["ms"] for row in valid]),
                        "process_cpu_seconds": consumed_cpu,
                        "inference_ms": stats(inference),
                        "inference_samples_ms": inference.copy(),
                        "executor_queue_ms": executor.queue_ms.copy(),
                        "executor_worker_ms": executor.worker_ms.copy(),
                        "samples": samples,
                    }
                rows["fallback_probe"] = await send("Where is my package?")
        finally:
            server.should_exit = True
            await task
            executor.shutdown(wait=True)
    return rows


def run(args):
    results = []
    for repeat in range(args.repeats):
        for clients in (1, 6, 12, 24):
            settings = (None, 4) if repeat % 2 == 0 else (4, None)
            for workers in settings:
                with TemporaryDirectory(prefix="rai-load-") as directory:
                    rows = asyncio.run(
                        trial(Path(directory), clients, workers, args.requests)
                    )
                results.append(
                    {
                        "repeat": repeat + 1,
                        "clients": clients,
                        "workers": workers,
                        "results": rows,
                    }
                )
                print(
                    repeat + 1, clients, workers, rows["agent/chat"]["ms"], flush=True
                )
    return {
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "logical_cpus": os.cpu_count(),
        "provider": "fake",
        "database": "fresh SQLite per trial",
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--requests", type=int, default=120)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 5 or not 24 <= args.requests <= 250:
        parser.error("Use 1–5 repeats and 24–250 requests per endpoint")
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(run(args), output, indent=2, allow_nan=False)
