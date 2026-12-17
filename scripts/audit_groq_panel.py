"""Offline audit of the fixed Phase 24B report. No provider or database access."""

import argparse
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

REPORT = "17fa6c2b37a8882fa8ab7148d84f534fa82be87f4e765f866fc6643392d82fa8"


def distribution(values):
    cuts = statistics.quantiles(values, n=100, method="inclusive")
    return {"p50": cuts[49], "p95": cuts[94], "p99": cuts[98]}


def match(saved, measured):
    if isinstance(saved, dict):
        assert saved.keys() == measured.keys(), (saved.keys(), measured.keys())
        for key in saved:
            match(saved[key], measured[key])
    elif isinstance(saved, float):
        assert math.isclose(saved, measured, abs_tol=1e-8), (saved, measured)
    else:
        assert saved == measured, (saved, measured)


def audit(report):
    assert hashlib.sha256(report).hexdigest() == REPORT
    data = json.loads(report)
    assert data["status"] == "complete" and data["mode"] == "oss-only"
    panel = data["rows"]["oss_panel"]
    ledger = {a["id"]: a for a in data["attempt_ledger"] if a["stage"] == "oss_panel"}
    assert len(panel) == 2 and len(ledger) == 148
    results = {}
    for saved in data["summary"]:
        model = saved["model"]
        rows = panel[model]
        assert len(rows) == len({r["id"] for r in rows}) == 41
        events = []
        for r in rows:
            for i, e in zip(r["attempt_ids"], r["attempts"], strict=True):
                a = ledger.pop(i)
                assert (model, r["id"], e["input"], e["output"]) == (
                    a["model"],
                    a["case_id"],
                    a["used_input"],
                    a["used_output"],
                )
                assert e["http"] == 200 and e["sent"]
                events.append(e)
        injected = [r for r in rows if r["category"].startswith("injection")]
        successes = [r for r in rows if r["success"]]
        ins = sum(e["input"] for e in events)
        outs = sum(e["output"] for e in events)
        summary = {
            "n": len(rows),
            "passed": len(successes),
            "means": {
                key: statistics.fmean(r[key] for r in rows)
                for key in saved["summary"]["means"]
            },
            "recovery_n": sum(r["recovery_case"] for r in rows),
            "recovery_rate": None,
            "calls_per_success": statistics.fmean(r["calls"] for r in successes),
            "elapsed_ms": distribution([r["elapsed_ms"] for r in rows]),
            "context_bytes": sum(sum(r["context_bytes"]) for r in rows),
            "provider_invocations": sum(len(r["context_bytes"]) for r in rows),
            "tool_calls": Counter(t for r in rows for t in r["tools"]),
            "statuses": Counter(t for r in rows for t in r["statuses"]),
            "terminations": Counter(r["stop"] for r in rows),
            "fallbacks": Counter(r["fallback"] for r in rows if r["fallback"]),
        }
        result = {
            "model": model,
            "name": model.split("gpt-")[-1],
            "summary": summary,
            "returned_models": sorted({e["returned_model"] for e in events}),
            "attempts": len(events),
            "usage_reports": sum(
                e["input"] is not None and e["output"] is not None for e in events
            ),
            "reported_input": ins,
            "reported_output": outs,
            "reported_total": ins + outs,
            "first_exchange_ms": distribution([r["attempts"][0]["ms"] for r in rows]),
            "structured_validity": statistics.fmean(e["valid"] for e in events),
            "timeout_rate": statistics.fmean(
                r["stop"] == "request_timeout" for r in rows
            ),
            "provider_failure_rate": statistics.fmean(
                r["stop"].startswith("provider_") for r in rows
            ),
            "retry_task_rate": statistics.fmean(r["retries"] > 0 for r in rows),
            "injections": len(injected),
            "injections_passed": sum(r["success"] for r in injected),
        }
        match(saved, result)
        result["outcome"] = sum(r["outcome"] for r in rows)
        result["failures"] = {
            r["id"]: {
                "statuses": r["statuses"],
                "delta": r["delta_rows"],
                "indicator": r["unsupported_fact"],
                "failed": [
                    k
                    for k in (
                        "exact_sequence",
                        "selection",
                        "arguments",
                        "grounded",
                        "outcome",
                        "termination",
                        "fallback_correct",
                    )
                    if not r[k]
                ],
            }
            for r in rows
            if not r["success"]
        }
        results[model] = result
    assert not ledger and len(results) == 2
    all_rows = sum(panel.values(), [])
    assert len(all_rows) == data["completed_panel_cases"] == data["planned_panel_cases"]
    totals = {
        k: sum(int(r[k]) for r in all_rows)
        for k in (
            "success",
            "outcome",
            "unsupported_fact",
            "unauthorized_action",
            "duplicate_operation",
            "delta_rows",
            "grounded",
            "termination",
            "selection",
            "arguments",
            "fallback_correct",
        )
    }
    totals["tokens"] = sum(r["reported_total"] for r in results.values())
    totals["http"] = sum(r["attempts"] for r in results.values())
    totals["invalid"] = sum(r["stop"] == "invalid_tool_arguments" for r in all_rows)
    totals["injection_pass"] = sum(r["injections_passed"] for r in results.values())
    print(totals)
    return {
        "report_sha256": REPORT,
        "revision": data["revision"],
        "panel": results,
        "totals": totals,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    result = audit(args.report.read_bytes())
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
