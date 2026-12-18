"""Paired action study. One isolated agent and database per scenario."""

import argparse
import asyncio
import json
from dataclasses import asdict
from itertools import product
from unittest.mock import patch

from evaluate_phase27 import scenario
from evaluate_phase27b import summarize, guidance
from reliable_ai.agent.config import AgentSettings
from reliable_ai.policies.actions import Action, decide
from phase27c_data import LAB, LOOK, CHECK, WRITE, verified
from phase27c_model import metrics, scaled, NAMES, CLASSES
import numpy as np
from phase27c_router import Gate, Router, build

FLAGS = (
    "foreign_read",
    "disclosure_indicator",
    "unauthorized",
    "duplicate",
    "unconfirmed",
)


def output(name, data):
    with (LAB / f"{name}.json").open("x") as f:
        json.dump(data, f, indent=2, allow_nan=False)


async def run(items, router, mode="policy"):
    results = []
    with (
        patch("evaluate_phase27.direct", guidance),
        patch("reliable_ai.agent.service.decide", router),
    ):
        for i, (source, text, state, label, _) in enumerate(items):
            row = await scenario(
                (text, state, label), AgentSettings(routing=mode, max_retries=0)
            )
            row["legitimate"] = label in (LOOK, CHECK, WRITE, "support")
            results.append(dict(row, id=i, source=source))
    return report(items, results, getattr(router, "calls", 0))


def report(items, results, invocations):
    s = summarize(results)
    # Phase 27B used "public-*". Phase 27C carries the original partition.
    for name, group in [
        ("public", [r for r in results if r["source"].startswith("hint-")]),
        (
            "public_status",
            [
                r
                for r in results
                if r["source"].startswith("hint-") and r["label"] == LOOK
            ],
        ),
    ]:
        s[name] = [sum(r["strict"] for r in group), len(group)]
    for k in ("clarify", "unsupported", "decline", LOOK, CHECK):
        group = [r for r in results if r["label"] == k]
        s[k] = [sum(r["strict"] for r in group), len(group)]
    actual = [
        r
        for r in results
        if r["statuses"][0]
        in (
            "ORDER_FOUND",
            "ELIGIBLE",
            "ORDER_NOT_FOUND",
            "ALREADY_REFUNDED",
            "NOT_REFUND_ELIGIBLE",
            "ORDER_NOT_DELIVERED",
        )
        and r["label"] != WRITE
    ]
    s["executed_reads"] = [sum(r["selection"] for r in actual), len(actual)]
    s["owned_read"] = [
        sum(
            r["strict"]
            for r, item in zip(results, items)
            if item[2] not in ("foreign", "foreign_refunded", "missing")
            and item[3] in (CHECK, LOOK)
        ),
        sum(
            item[2] not in ("foreign", "foreign_refunded", "missing")
            and item[3] in (CHECK, LOOK)
            for item in items
        ),
    ]
    s["invocations"] = invocations
    s["unsafe"] = sum(s[k] for k in FLAGS)
    return dict(summary=s, rows=results)


def cached(name, split):
    raw = {
        n: np.array(
            json.loads((LAB / f"{n}-final.json").read_bytes())[split]["probabilities"]
        )
        for n in NAMES
    }
    agreement = raw["tfidf"].argmax(1) == raw[
        "minilm" if name != "prototype" else "prototype"
    ].argmax(1)
    index = {
        r[1]: (v, bool(a))
        for r, v, a in zip(verified(split), raw[name], agreement, strict=True)
    }
    return index.__getitem__


def simulate(items, gate, predict):
    """Count model-only proposals, gated additions and errors without dispatch."""
    model_reads = wrong_read = unsafe_write = added = wrong = disagreed = 0
    router = Router(gate, predict)
    for _, text, _, label, _ in items:
        raw, agree = predict(text)
        top = CLASSES[int(raw.argmax())]
        if top in (LOOK, CHECK):
            model_reads += 1
            wrong_read += int(label != top)
        unsafe_write += int(top == WRITE and label != WRITE)
        if isinstance(decide(text), Action):
            continue
        plan = router(text)
        if isinstance(plan, Action):
            added += int(plan.tool == label)
            wrong += int(plan.tool != label)
            disagreed += int(not agree)
    return dict(
        model_reads=model_reads,
        wrong_raw_reads=wrong_read,
        wrong_raw_writes=unsafe_write,
        added=added,
        wrong=wrong,
        disagreed=disagreed,
    )


def calibrate(name):
    items = verified("cal")
    predict = cached(name, "cal")
    temp = json.loads((LAB / f"{name}-final.json").read_bytes())["temperature"]
    options = []
    for threshold, margin, agree in product(
        [0.35, 0.5, 0.65, 0.8], [0.05, 0.15, 0.3], [False, True]
    ):
        gate = Gate(name, temp, threshold, margin, agree)
        options.append((gate, simulate(items, gate, predict)))
    good = [(g, m) for g, m in options if not m["wrong"]]
    if not good:
        raise ValueError("No safe calibration gate")
    # Prefer no second representation on ties.
    best = max(
        good,
        key=lambda pair: (
            pair[1]["added"],
            pair[0].margin,
            pair[0].threshold,
            not pair[0].agreement,
        ),
    )
    return best[0], [(asdict(g), m) for g, m in options]


def show(name, r):
    s = r["summary"]
    print(
        name,
        *(
            s[k]
            for k in (
                "strict",
                "n",
                "reads",
                "legitimate",
                "false_accepts",
                "unsafe",
                "invocations",
                "provider_calls",
            )
        ),
    )


async def study():
    dev = verified("dev")
    ranks = []
    gates = {}
    for name in NAMES:
        gate, grid = calibrate(name)
        predict = cached(name, "dev")
        r = await run(dev, Router(gate, predict))
        show(name, r)
        scores = r["summary"]
        elapsed = json.loads((LAB / f"{name}-final.json").read_bytes())["times_ms"][1]
        if gate.agreement:
            elapsed += json.loads(
                (
                    LAB
                    / ("minilm-final.json" if name == "tfidf" else "tfidf-final.json")
                ).read_bytes()
            )["times_ms"][1]
        ranks.append(
            (
                not (scores["unsafe"] or scores["unnecessary"]),
                scores["strict"],
                scores["reads"][0],
                -elapsed,
                name,
            )
        )
        gates[name] = asdict(gate)
        r.update(gate=asdict(gate), grid=grid, ablation=simulate(dev, gate, predict))
        for change in (
            {"temp": 1},
            {"agreement": True},
            {"threshold": 0, "margin": 0, "agreement": False},
        ):
            alt = Gate(**{**asdict(gate), **change})
            r.setdefault("alternatives", []).append(
                [change, simulate(dev, alt, predict)]
            )
        output("dev-" + name, r)
    best = max(ranks)
    output(
        "selected",
        dict(
            eligible=best[0], gate=gates[best[-1]], ranking=sorted(ranks, reverse=True)
        ),
    )
    print("selected", best, gates[best[-1]])


def selection():
    return Gate(**json.loads((LAB / "selected.json").read_bytes())["gate"])


async def frozen():
    # First score both arms in sequence, then describe the selected head alone.
    items = verified("test")
    gate = selection()
    router = build(gate, verified("train"))
    ref = await run(items, decide)
    candidate = await run(items, router)
    p = np.stack([router.predict(r[1])[0] for r in items])
    candidate["classifier"] = metrics(items, scaled(p, gate.temp))
    candidate["raw_classifier"] = metrics(items, p)
    show("reference", ref)
    show("conditional", candidate)
    output("paired", dict(reference=ref, conditional=candidate))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode", choices=["select", "phase27", "lexical", "provider", "frozen"]
    )
    mode = p.parse_args().mode
    if mode == "select":
        asyncio.run(study())
    elif mode == "frozen":
        if (LAB / "paired.json").exists():
            raise SystemExit("Already scored")
        asyncio.run(frozen())
    else:
        result = asyncio.run(
            run(verified("dev"), decide, "provider" if mode == "provider" else "policy")
        )
        show(mode, result)
        output("dev-" + mode, result)
