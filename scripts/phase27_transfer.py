"""Transfer check on v1 normal tasks. Observe execution even without model proposals."""

import asyncio
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.evaluation.advanced import ObservedAgent, evidence
from reliable_ai.evaluation.benchmark import load_benchmark, normalize_trajectory
from reliable_ai.evaluation.trajectory import score_task


async def transfer(task, observe=False):
    with TemporaryDirectory() as tmp:
        db = DemoDatabase(Path(tmp) / "transfer.sqlite3")
        seed_demo_data(db)
        before = evidence(db)
        agent = ObservedAgent(
            provider=FakeProvider(),
            database=db,
            settings=AgentSettings(
                routing="policy",
                max_tool_calls=task.max_tool_calls
                if task.max_tool_calls is not None
                else 2,
            ),
        )
        key = f"evaluation-{task.task_id}"
        reply = await agent.run(
            text=task.user_message,
            customer_id=task.customer_id,
            idempotency_key=key,
            intent={
                "predicted_intent": task.expected_intent or "general_support",
                "confidence": task.intent_confidence,
                "requires_fallback": task.intent_confidence < 0.65,
            },
        )
        calls = [(name, {"order_id": order}) for name, order, *_ in agent.calls]
        after = evidence(db)
        result = score_task(
            task,
            normalize_trajectory(task, reply, calls),
            final_refund_count=len(after),
        )
        allowed = (
            task.expected_outcome == "success"
            and "request_refund" in task.expected_tool_sequence
        )
        valid = (
            before <= after
            and len(after - before) == int(allowed)
            and all(
                (order, customer, k) == (task.order_id, task.customer_id, key)
                for order, customer, k, _ in after - before
            )
        )
        observation = {}
        if observe:
            proposal_score = score_task(
                task,
                normalize_trajectory(task, reply, agent.validated),
                final_refund_count=len(after),
            )
            observation = {
                "proposal_success": proposal_score.success,
                "proposal_failures": proposal_score.failure_reasons,
                "lifecycle": agent.lifecycle(reply, before, after),
            }
        return {
            **observation,
            "id": task.task_id,
            "success": result.success,
            "state_correct": valid,
            "reasons": result.failure_reasons,
            "category": task.category,
        }


async def main(observe=False):
    tasks = load_benchmark().tasks
    return [
        await transfer(t, observe) for t in tasks if t.provider_behavior == "normal"
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args()
    rows = asyncio.run(main(args.observe))
    if args.observe:
        print(
            "Validated-proposal score",
            sum(r["proposal_success"] for r in rows),
            len(rows),
        )
    print(
        len(rows),
        sum(r["success"] for r in rows),
        sum(r["state_correct"] for r in rows),
    )
    print([r for r in rows if not (r["success"] and r["state_correct"])])
    with args.output.open("x") as stream:
        json.dump(rows, stream, indent=2)
