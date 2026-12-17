from pathlib import Path
import asyncio
import json
import pytest

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.evaluation.advanced import ObservedAgent, Script, evidence
from reliable_ai.evaluation.scenarios import ALPHA, KEY, WRITE, call


@pytest.mark.parametrize("mode", ["limit", "invalid", "repeat", "create"])
def test_lifecycle_separates_validation_dispatch_and_effects(tmp_path: Path, mode):
    db = DemoDatabase(tmp_path / "events.db")
    seed_demo_data(db)
    order = "ORD-DEMO-1001"
    good = call(WRITE, {"order_id": order})
    provider = {
        "invalid": Script([call(WRITE, {"customer_id": ALPHA})]),
        "repeat": Script([good, good]),
    }.get(mode, FakeProvider())
    agent = ObservedAgent(
        database=db,
        provider=provider,
        settings=AgentSettings(
            routing="provider" if mode == "repeat" else "constrained",
            max_tool_calls=0 if mode == "limit" else 2,
        ),
    )
    before = evidence(db)
    reply = asyncio.run(
        agent.run(
            text=f"Process a refund for {order}",
            customer_id=ALPHA,
            idempotency_key=KEY,
            intent={
                "predicted_intent": "support",
                "confidence": 0.1,
                "requires_fallback": True,
            },
        )
    )
    log = agent.lifecycle(reply, before, evidence(db))
    assert log["proposed"] == (2 if mode == "repeat" else 1)
    assert (
        log["validated"] == {"limit": 1, "invalid": 0, "repeat": 2, "create": 1}[mode]
    )
    assert log["rejected"] == int(mode != "create")
    assert (
        log["executed"]
        == log["completed"]
        == log["inserted"]
        == int(mode in {"create", "repeat"})
    )
    assert log["removed"] == 0
    assert all(v not in json.dumps(log) for v in [ALPHA, order, KEY])
