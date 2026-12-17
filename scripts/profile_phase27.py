"""Serial, in-process classified chat. No HTTP transport, authentication or external inference."""

import argparse
import asyncio
import json
import os
import platform
import statistics
import time
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider
from reliable_ai.agent.schemas import AgentChatRequest
from reliable_ai.agent.service import AgentOrchestrator
from reliable_ai.api.services.model_service import ModelService
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.evaluation.advanced import Recorder
from reliable_ai.evaluation.scenarios import ALPHA, KEY

WORKLOAD = (
    "Track order ORD-DEMO-1001",
    "Is ORD-DEMO-1004 eligible for a refund?",
    "Can you help?",
    "Please request a refund for ORD-DEMO-1001",
)
clock = time.perf_counter_ns


class TimedAgent(AgentOrchestrator):
    def _execute(self, *args):
        started = clock()
        result = super()._execute(*args)
        self.tool_time = clock() - started
        return result


def describe(ns):
    cuts = statistics.quantiles(ns, n=100, method="inclusive")
    return [round(t / 1000, 2) for t in (cuts[49], cuts[94], cuts[98])]


async def main(args):
    t = clock()
    model = ModelService(
        model_path=args.models / "intent_classifier.joblib",
        metadata_path=args.models / "metadata.json",
        confidence_threshold=0.65,
    )
    model.load()
    load_ms = (clock() - t) / 1e6
    out = {}
    for workload in ("unique", "mixed", "repeat"):
        out[workload] = await sample(model, workload, args.uncached, load_ms)
    with args.output.open("x") as f:
        json.dump(out, f)


async def sample(model, workload, uncached, load_ms):
    with TemporaryDirectory() as tmp:
        db = DemoDatabase(Path(tmp) / "perf.sqlite3")
        seed_demo_data(db)
        settings = AgentSettings.from_environment()
        assert settings.provider == "fake" and not settings.missing_credentials
        # No recorder overhead in timed service calls.
        agent = TimedAgent(database=db, settings=settings, provider=FakeProvider())
        rows = defaultdict(list)
        for i in range(-40, 400):
            unique = workload == "unique" or (workload == "mixed" and i % 4 != 3)
            text = f"Track order ORD-DEMO-{5000 + i}" if unique else WORKLOAD[i % 4]
            agent.tool_time = 0
            a = clock()
            body = AgentChatRequest(text=text, idempotency_key=KEY)
            b = clock()
            intent = (
                model.predict(body.text)
                if uncached
                else model.predict_for_chat(body.text, ALPHA)
            )
            c = clock()
            reply = await agent.run(
                text=body.text,
                customer_id=ALPHA,
                idempotency_key=body.idempotency_key,
                intent=intent,
            )
            d = clock()
            reply.model_dump_json()
            e = clock()
            if i >= 0:
                assert (
                    reply.termination_reason == "completed"
                    and not reply.fallback_reason
                )
                expected = (
                    "ORDER_FOUND",
                    "NOT_REFUND_ELIGIBLE",
                    "direct_response",
                    "IDEMPOTENT_REPLAY",
                )[i % 4]
                if unique:
                    expected = "ORDER_NOT_FOUND"
                assert reply.execution_trace[0].tool_result_status == expected
                for k, v in zip(
                    (
                        "validation",
                        "predict",
                        "agent",
                        "tool_worker",
                        "serialize",
                        "total",
                    ),
                    (b - a, c - b, d - c, agent.tool_time, e - d, e - a),
                ):
                    rows[k].append(v)
        recorder = Recorder(FakeProvider())
        agent.provider = recorder
        for j in range(4):
            text = (
                f"Track order ORD-DEMO-{9000 + j}"
                if workload == "unique" or (workload == "mixed" and j != 3)
                else WORKLOAD[j]
            )
            await agent.run(
                text=text,
                customer_id=ALPHA,
                idempotency_key=KEY,
                intent=model.predict(text),
            )
        out = {
            "os": platform.platform(),
            "cpu": os.getenv("PROCESSOR_IDENTIFIER", platform.processor()),
            "python": platform.python_version(),
            "model": intent["model_version"],
            "load_ms": load_ms,
            "n": 400,
            "warmup": 40,
            "serial_per_s": 400e9 / sum(rows["total"]),
            "us": {k: describe(v) for k, v in rows.items()},
            "invocations_per_four": len(recorder.sizes),
            "context_bytes_per_four": sum(recorder.sizes),
        }
        print(workload, out["us"]["total"], round(out["serial_per_s"], 1))
        return {**out, "samples_ns": rows}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("models", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--uncached", action="store_true")
    asyncio.run(main(p.parse_args()))
