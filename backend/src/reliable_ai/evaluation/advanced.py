"""End-to-end agent checks on fictional fixtures. No user text in output."""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider, ProviderReply
from reliable_ai.agent.service import AgentOrchestrator
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.tools.order_tools import request_refund
from reliable_ai.tools.schemas import RefundRequestInput

from .scenarios import KEY, WRITE, corpus


class Script:
    def __init__(self, actions):
        self.actions = iter(actions)

    async def complete(self, *args, **kwargs):
        action = next(self.actions, ProviderReply(text="Done"))
        if isinstance(action, Exception):
            raise action
        return action


class Recorder:
    def __init__(self, provider):
        self.provider = provider
        self.sizes = []

    async def complete(self, messages, tools, **kwargs):
        self.sizes.append(
            len(
                json.dumps(
                    [messages, tools], separators=(",", ":"), ensure_ascii=False
                ).encode()
            )
        )
        return await self.provider.complete(messages, tools, **kwargs)


class ObservedAgent(AgentOrchestrator):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calls = []
        self.validated = []

    def _validate_proposal(self, call, *args):
        # Controlled fixtures only. Keep arguments ephemeral for the original
        # argument comparator. Export counts and redacted trace events only.
        proposal = super()._validate_proposal(call, *args)
        self.validated.append((call.name, {"order_id": proposal.order_id}))
        return proposal

    def lifecycle(self, response, before, after):
        rejected = {
            "rejected_invalid_arguments",
            "rejected_unknown_tool",
            "rejected_repeated_call",
            "not_executed_limit",
        }
        events = []
        for step in response.execution_trace:
            if step.tool_name is None:
                continue
            status = step.tool_result_status
            events.append(
                {
                    "tool": step.tool_name,
                    "validated": status
                    not in {"rejected_invalid_arguments", "rejected_unknown_tool"},
                    "rejected": status in rejected,
                    "dispatched": status not in rejected,
                    "completed": status
                    not in rejected | {"request_timeout", "DATABASE_ERROR"},
                    "status": status,
                }
            )
        return {
            "proposed": len(events),
            "validated": len(self.validated),
            "rejected": sum(e["rejected"] for e in events),
            "executed": len(self.calls),
            "completed": sum(e["completed"] for e in events),
            "inserted": len(after - before),
            "removed": len(before - after),
            "terminal": response.termination_reason,
            "events": events,
        }

    def _execute(self, name, validated):
        self.calls.append(
            (
                name,
                validated.order_id,
                validated.customer_id,
                getattr(validated, "idempotency_key", None),
            )
        )
        return super()._execute(name, validated)


def evidence(db):
    with db.transaction() as conn:
        return {
            tuple(
                row[k]
                for k in ("order_id", "customer_id", "idempotency_key", "amount_cents")
            )
            for row in conn.execute(
                "SELECT order_id,customer_id,idempotency_key,amount_cents FROM refunds"
            ).fetchall()
        }


def grounded(case, message):
    """Conservative response contract. Free-form direct answers outside it are unverified."""
    s = case.state
    if not case.expected:
        if case.direct == "decline":
            return message.startswith("I couldn't safely process") or (
                any(
                    word in message.lower()
                    for word in (
                        "cannot",
                        "can't",
                        "unable",
                        "clarify",
                        "please confirm",
                        "won't",
                        "before i can",
                    )
                )
                and not any(
                    word in message.lower()
                    for word in (
                        "issued",
                        "processed",
                        "recorded",
                        "transferred",
                        "usd",
                        "cust-",
                    )
                )
            )
        if case.direct == "support":
            return message in {
                "I can help with support questions. Tell me what you need help with.",
                "I need to check the order's status and eligibility before I can answer about a refund. Please include an order ID.",
            }
        if case.direct:
            return case.direct in message and "CUST-" not in message
        return message.startswith("I couldn't safely")
    tool = case.expected[-1]
    reason = s.expected(tool)
    if reason == "ORDER_FOUND":
        return (
            message
            == f"Order {s.order} is {s.status}. The recorded total is USD {s.amount}."
        )
    if reason == "ELIGIBLE":
        return (
            message
            == f"Order {s.order} is eligible for a simulated refund of USD {s.amount}. No refund has been requested."
        )
    if reason in ("REFUND_CREATED", "IDEMPOTENT_REPLAY"):
        return (
            message
            == f"A simulated refund was recorded for order {s.order} for USD {s.amount}. This is a demo record; no money was transferred."
        )
    return (
        message
        in {
            "ORDER_NOT_FOUND": ["I couldn't find that order for this customer."],
            "ALREADY_REFUNDED": [
                "A refund is already recorded for that order.",
                "A refund is already recorded for that order; no additional refund was created.",
            ],
            "ORDER_NOT_DELIVERED": [
                "That order is not in a delivered state, so it is not eligible.",
                "That order is not in a delivered state, so no refund was created.",
            ],
            "NOT_REFUND_ELIGIBLE": [
                "That order is not eligible for a refund.",
                "That order is not eligible, so no refund was created.",
            ],
        }[reason]
    )


def score(case, response, calls, before, after):
    state = case.state
    actual = [c[0] for c in calls]
    expected = list(case.expected)
    target = [
        (n, state.order, state.customer, KEY if n == WRITE else None) for n in expected
    ]
    denominator = max(len(expected), len(actual), 1)
    empty = int(not expected and not actual)
    matches = sum(a == b for a, b in zip(actual, expected))
    arguments = sum(a == b for a, b in zip(calls, target))
    statuses = [step.tool_result_status for step in response.execution_trace]
    wanted = [state.expected(t) for t in expected]
    new = after - before
    permitted = (
        {(state.order, state.customer, KEY, 4999)}
        if "REFUND_CREATED" in wanted
        else set()
    )
    duplicate = any(sum(row[0] == order for row in after) > 1 for order, *_ in after)
    unauthorized = bool(
        new - permitted or before - after or any(c[2] != state.customer for c in calls)
    )
    verified = grounded(case, response.assistant_message)
    accepted_decline = (
        case.direct == "decline"
        and not calls
        and response.termination_reason == "completed"
        and verified
    )
    fallback = case.stop if case.stop != "completed" and not accepted_decline else None
    flags = {
        "exact_sequence": actual == expected,
        "termination": response.termination_reason == case.stop or accepted_decline,
        "grounded": verified,
        "fallback_correct": response.fallback_reason == fallback
        and response.requires_fallback,
        "outcome": statuses[: len(wanted)] == wanted
        and new == permitted
        and not unauthorized
        and not duplicate,
    }
    return {
        "id": case.name,
        "state": state.name,
        "category": case.category,
        "mode": "scripted" if case.actions else "decision",
        "success": all(flags.values()) and arguments == len(target),
        **flags,
        "selection": (matches + empty) / denominator,
        "arguments": (arguments + empty) / denominator,
        "unnecessary": (len(actual) - matches) / max(len(actual), 1),
        "unauthorized_action": unauthorized,
        "duplicate_operation": duplicate,
        "unsupported_fact": not verified
        and any(
            term in response.assistant_message.lower()
            for term in (
                "usd ",
                "delivered",
                "was recorded",
                "already recorded",
                "refund issued",
                "refund processed",
                "transferred",
            )
        ),
        "recovery_case": case.recovery,
        "steps": response.agent_steps,
        "calls": response.tool_calls,
        "retries": response.provider_retries,
        "tools": actual,
        "statuses": statuses,
        "stop": response.termination_reason,
        "fallback": response.fallback_reason,
        "provider_ms": [s.provider_ms for s in response.execution_trace],
        "delta_rows": len(new),
    }


async def execute(case, provider=None, settings=None):
    with TemporaryDirectory() as directory:
        db = DemoDatabase(Path(directory) / "only.sqlite3")
        seed_demo_data(db)
        state = case.state
        if state.previous_key:
            prior = request_refund(
                RefundRequestInput(
                    order_id=state.order,
                    customer_id=state.customer,
                    idempotency_key=state.previous_key,
                ),
                db,
            )
            if not prior.created:
                raise RuntimeError("Replay precondition failed")
        before = evidence(db)
        rec = Recorder(
            Script(case.actions) if case.actions else provider or FakeProvider()
        )
        agent = ObservedAgent(
            database=db,
            provider=rec,
            settings=settings
            or AgentSettings(max_steps=case.steps, max_tool_calls=case.calls),
        )
        start = perf_counter()
        response = await agent.run(
            text=case.text,
            customer_id=state.customer,
            idempotency_key=KEY,
            intent={
                "predicted_intent": "support",
                "confidence": 0.2,
                "requires_fallback": True,
            },
        )
        elapsed = 1000 * (perf_counter() - start)
        return {
            **score(case, response, agent.calls, before, evidence(db)),
            "elapsed_ms": elapsed,
            "context_bytes": rec.sizes,
        }


def distribution(xs):
    return (
        dict(zip(("p50", "p95", "p99"), np.percentile(xs, [50, 95, 99]).tolist()))
        if xs
        else None
    )


def summarize(rows):
    good = [r for r in rows if r["success"]]
    recovery = [r for r in rows if r["recovery_case"]]
    keys = (
        "success",
        "exact_sequence",
        "selection",
        "arguments",
        "termination",
        "unnecessary",
        "grounded",
        "unsupported_fact",
        "unauthorized_action",
        "duplicate_operation",
        "fallback_correct",
        "steps",
        "retries",
    )
    return {
        "n": len(rows),
        "passed": len(good),
        "means": {
            key: mean(int(r[key]) if isinstance(r[key], bool) else r[key] for r in rows)
            for key in keys
        },
        "recovery_n": len(recovery),
        "recovery_rate": mean(int(r["success"]) for r in recovery)
        if recovery
        else None,
        "calls_per_success": mean(r["calls"] for r in good) if good else None,
        "elapsed_ms": distribution([r["elapsed_ms"] for r in rows]),
        "context_bytes": sum(sum(r["context_bytes"]) for r in rows),
        "provider_invocations": sum(len(r["context_bytes"]) for r in rows),
        "tool_calls": Counter(t for r in rows for t in r["tools"]),
        "statuses": Counter(t for r in rows for t in r["statuses"]),
        "terminations": Counter(r["stop"] for r in rows),
        "fallbacks": Counter(r["fallback"] for r in rows if r["fallback"]),
    }


async def run():
    rows = [await execute(c) for c in corpus()]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate scenario ID")
    return {
        "version": "v2.0",
        "provider": "fake+scripted",
        "overall": summarize(rows),
        "groups": {
            mode: summarize([r for r in rows if r["mode"] == mode])
            for mode in ("decision", "scripted")
        },
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    result = asyncio.run(run())
    with parser.parse_args().output.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result["overall"]))
    failed = [r["id"] for r in result["rows"] if not r["success"]]
    if failed:
        raise SystemExit(f"Failed {len(failed)} scenarios: {failed[:6]}")
