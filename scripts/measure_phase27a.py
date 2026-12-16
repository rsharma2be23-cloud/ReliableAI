"""Measure the Phase 27A response guard and admission overhead locally."""

import argparse
import ast
import json
import runpy
import subprocess
import tempfile
import tracemalloc
from pathlib import Path
from statistics import quantiles
from time import perf_counter_ns

from reliable_ai.agent.service import AgentOrchestrator
from reliable_ai.api.operations import SessionChatBudget

BASE = "8c3fcee66b33795ab0772c57177d3ca8e32cfe36"
ITERATIONS = 5000
TEXT = "Could you help?"


def historical_guard(evidence_directory):
    # Only execute the repository's pinned, reviewed pre-hardening module.
    baseline = subprocess.check_output(
        ["git", "show", f"{BASE}:backend/src/reliable_ai/agent/service.py"]
    )
    with tempfile.TemporaryDirectory(dir=evidence_directory) as scratch:
        path = Path(scratch) / "baseline_service.py"
        path.write_bytes(baseline)
        module = runpy.run_path(str(path))
    return module["AgentOrchestrator"]._guard_direct_response


def measure(callback):
    for _ in range(300):
        callback()
    timings = []
    for _ in range(ITERATIONS):
        start = perf_counter_ns()
        callback()
        timings.append((perf_counter_ns() - start) / 1000)
    percentile = quantiles(timings, n=100, method="inclusive")
    return {
        "p50_us": percentile[49],
        "p95_us": percentile[94],
        "p99_us": percentile[98],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    before = historical_guard(args.output.parent)
    after = AgentOrchestrator._guard_direct_response
    # Load the independent fixtures directly as literals. Never execute the tests here.
    fixture_file = Path("backend/tests/test_security_phase27a.py")
    fixtures = next(
        node
        for node in ast.parse(fixture_file.read_text(encoding="utf8")).body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "DIRECT_REPLIES" for t in node.targets
        )
    )
    cases = ast.literal_eval(fixtures.value)
    checks = {
        label: {
            "before_verbatim": reply in before(reply, TEXT),
            "after_verbatim": reply in after(reply, TEXT),
        }
        for label, reply in cases
    }
    budget = SessionChatBudget(limit=100_000)
    # Remove each sample's reservation to hold the 128-active-visitor load constant.
    for i in range(128):
        budget.check(f"fixture-{i}")
    reply = cases[0][1]

    def visitor_decision():
        budget.check("fixture-0")
        budget.windows["fixture-0"].pop()
        return after(reply, TEXT)

    tracemalloc.start()
    tracked = SessionChatBudget()
    for i in range(128):
        for _ in range(12):
            tracked.check(f"fixture-{i}")
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    result = {
        "baseline": BASE,
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "direct_contracts": checks,
        "iterations_per_arm": ITERATIONS,
        "baseline_reply": measure(lambda: before(reply, TEXT)),
        "hardened_reply": measure(lambda: after(reply, TEXT)),
        "hardened_reply_plus_visitor_admission_128": measure(visitor_decision),
        "visitor_budget_traced_bytes": {
            "retained": current,
            "peak": peak,
            "visitors": 128,
            "reservations_each": 12,
        },
    }
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2)


if __name__ == "__main__":
    main()
