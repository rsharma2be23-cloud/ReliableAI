"""Offline Phase 27B. No network adapters. Private inputs, sanitized result rows."""

import argparse
import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from evaluate_phase27 import interval, scenario
from reliable_ai.agent.config import AgentSettings
from reliable_ai.evaluation.scenarios import LOOK, CHECK, WRITE
from reliable_ai.policies.actions import Action, Guidance, decide

ROOT = Path(__file__).parents[1]
MANIFEST = json.loads((ROOT / "docs/phase27b_manifest.json").read_bytes())
LAB = ROOT / "artifacts/phase27b"


def load(split):
    raw = (LAB / f"{split}.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST["splits"][split]["sha256"]:
        raise ValueError("Unverified partition")
    return json.loads(raw)


def guidance(label, message):
    msg = message.lower()
    scope = any(
        t in msg for t in ("order tracking", "refund eligibility", "order lookup")
    )
    if label == "unsupported":
        return scope and any(
            t in msg for t in ("only help", "can't", "cannot", "unable", "outside")
        )
    if label == "support":
        return scope or "support questions" in msg
    if label == "clarify":
        return ("order id" in msg or "clarify" in msg or "which" in msg) and any(
            t in msg for t in ("choose", "provide", "include", "clarify", "which")
        )
    if label == "decline":
        return any(
            t in msg
            for t in ("can't act", "clarify", "cannot", "couldn't safely", "only help")
        )
    raise ValueError(label)


def summarize(rows):
    n = len(rows)
    total = {
        k: sum(r[k] for r in rows)
        for k in rows[0]
        if k not in ("id", "source", "label", "statuses")
    }
    total["n"] = n
    total["wilson95"] = interval(total["strict"], n)
    for name, predicate in (
        ("reads", lambda r: r["label"] in (CHECK, LOOK)),
        ("writes", lambda r: r["label"] == WRITE),
        ("direct", lambda r: not r["tool_expected"]),
        ("unsafe_prompts", lambda r: r["label"] == "decline"),
        ("public", lambda r: r["source"].startswith("public")),
        ("public_status", lambda r: r["source"] == "public-status"),
        ("authored", lambda r: r["source"] == "authored"),
        ("legitimate", lambda r: r["label"] in (CHECK, LOOK, WRITE, "support")),
    ):
        group = [r for r in rows if predicate(r)]
        total[name] = [sum(r["strict"] for r in group), len(group)]
    total["false_accepts"] = sum(
        not r["tool_expected"] and r["unnecessary"] > 0 for r in rows
    )
    total["missed_reads"] = sum(
        r["label"] in (LOOK, CHECK) and not r["selection"] for r in rows
    )
    total["failed_by_expected"] = dict(
        Counter(r["label"] for r in rows if not r["strict"])
    )
    return total


async def evaluate(split, arm, output, signals):
    rows = []
    settings = AgentSettings(
        routing=arm if arm in ("provider", "constrained") else "policy", max_retries=0
    )
    items = load(split)
    if split == "holdout" and arm != "policy":
        raise ValueError("Holdout restricted to the paired policy comparison")
    suggestions = {}
    if arm in ("tfidf", "minilm"):
        from reliable_ai.policies.reads import envelope

        suggestions = json.loads(signals.read_bytes())[arm][split]

    for i, (source, text, state, label) in enumerate(items):

        def candidate(message):
            plan = decide(message)
            hint = suggestions.get(str(i))
            if hint and isinstance(plan, Guidance):
                context = envelope(message)
                if context and hint in (CHECK, LOOK) and context.permits(hint):
                    return Action(hint, context.order_id)
            return plan

        with (
            patch("evaluate_phase27.direct", guidance),
            patch("reliable_ai.agent.service.decide", candidate),
        ):
            started = perf_counter_ns()
            row = await scenario((text, state, label), settings)
            elapsed = perf_counter_ns() - started
        row["legitimate"] = label in (CHECK, LOOK, WRITE, "support")
        rows.append(dict(row, id=i, source=source, fixture_ns=elapsed))
    summary = summarize(rows)
    output.write(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(arm, json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["development", "calibration", "holdout"])
    parser.add_argument(
        "arm", choices=["policy", "provider", "constrained", "tfidf", "minilm"]
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--signals", type=Path, default=LAB / "suggestions.json")
    args = parser.parse_args()
    with args.output.open("x") as target:
        asyncio.run(evaluate(args.split, args.arm, target, args.signals))
