"""Failures before reading and after durable writes require distinct responses."""

import asyncio
from contextlib import contextmanager

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider
from reliable_ai.agent.service import AgentOrchestrator
from reliable_ai.database.connection import DemoDatabase, DatabaseError
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.evaluation.advanced import evidence
from reliable_ai.evaluation.scenarios import ALPHA, KEY


def chat(db, text):
    agent = AgentOrchestrator(
        database=db, provider=FakeProvider(), settings=AgentSettings()
    )
    return asyncio.run(
        agent.run(
            text=text,
            customer_id=ALPHA,
            idempotency_key=KEY,
            intent={
                "predicted_intent": "support",
                "confidence": 0.2,
                "requires_fallback": True,
            },
        )
    )


def test_commit_acknowledgment_loss_and_same_key_recovery(tmp_path, monkeypatch):
    db = DemoDatabase(tmp_path / "once.db")
    seed_demo_data(db)
    before = evidence(db)
    transact = db.refund_transaction

    @contextmanager
    def lost_ack(*args):
        with transact(*args) as conn:
            yield conn
        raise DatabaseError("private diagnostic")

    text = "Process refund for ORD-DEMO-1001"
    with monkeypatch.context() as patch:
        patch.setattr(db, "refund_transaction", lost_ack)
        response = chat(db, text)
    assert response.fallback_reason == "tool_failure"
    assert "unknown" in response.assistant_message
    assert "private" not in response.model_dump_json()
    assert "recorded" not in response.assistant_message
    after = evidence(db)
    assert after - before == {("ORD-DEMO-1001", ALPHA, KEY, 4999)}
    retry = chat(db, text)
    assert retry.execution_trace[0].tool_result_status == "IDEMPOTENT_REPLAY"
    assert "USD 49.99" in retry.assistant_message
    assert evidence(db) == after


def test_unavailable_lookup_does_not_assert_absence(tmp_path, monkeypatch):
    db = DemoDatabase(tmp_path / "offline.db")

    def offline():
        raise DatabaseError("private diagnostic")

    monkeypatch.setattr(db, "transaction", offline)
    response = chat(db, "Track ORD-DEMO-1001")
    assert response.fallback_reason == "tool_failure"
    assert "verify" in response.assistant_message
    assert "couldn't find" not in response.assistant_message
    assert "private" not in response.model_dump_json()
