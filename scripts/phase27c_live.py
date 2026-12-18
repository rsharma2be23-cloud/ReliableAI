"""Explicitly released, sequential Phase 27B stages. No automatic provider fallback."""

import argparse
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess

import httpx
from phase27b_protocol import STAGES, StagedQuota, protocol
from reliable_ai.evaluation import groq_quota
from reliable_ai.evaluation.advanced import execute
from reliable_ai.evaluation.compare import Budget, Plan, Target
from reliable_ai.evaluation.groq_free import (
    ENDPOINT,
    KEY_ENV,
    Limits,
    MAX_INPUT,
    MAX_OUTPUT,
    GroqProvider,
    checkpoint,
    smoke_passed,
)
from reliable_ai.evaluation.groq_quota import QuotaStop
from reliable_ai.evaluation.scenarios import Case, STATES, TOOLS, corpus

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "artifacts/phase27c/future-groq"
# Pinned, fictional rows from the reviewed development partition only.
LINES = {93: 2, 4: 7, 37: 19, 63: 26, 57: 35, 77: 22, 100: 24}
FIXTURE_HASH = "3c051e909a66a0187d289385d0877d19d82a26843956b611b2832671e826ae26"


def cases():
    source = (ROOT / "scripts/phase27b_cases.txt").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source).hexdigest() != FIXTURE_HASH:
        raise ValueError("Pilot provenance changed")
    lines = source.decode("utf-8-sig").splitlines()
    items = {c.name: c for c in corpus() if not c.actions}
    for index, line in LINES.items():
        action, fixture, text = lines[line - 1].split("|")
        state = next(s for s in STATES if s.name == fixture)
        key = f"dev-{index}"
        items[key] = Case(
            key,
            state,
            text.replace("#", state.order),
            (action,) if action in TOOLS else (),
            direct="" if action in TOOLS else action,
        )
    return items


def target_for(model):
    return Target(
        name=model.split("/")[-1],
        model=model,
        base_url=ENDPOINT,
        key_env=KEY_ENV,
        input_usd_per_million=0,
        output_usd_per_million=0,
    )


def provenance(revision, limits, mock):
    return dict(
        revision=revision,
        limits=limits.model_dump(),
        mode="mock" if mock else "operator-attested-free",
        protocol=protocol(),
        fixture_sha256=FIXTURE_HASH,
        timeout_seconds=30,
        provider_seconds=12,
        pricing="zero allowance, no paid fallback",
        service_tier="on_demand",
    )


def report(q, meta, stage, status):
    rows = [
        dict(stage=k[0], model=k[1], case_id=k[2], result=r)
        for k in q.caps
        if (r := q.result(k)) is not None
    ]
    summary = {}
    for s in STAGES:
        for model in meta["protocol"]["models"]:
            group = [
                r["result"] for r in rows if r["stage"] == s and r["model"] == model
            ]
            summary[f"{s}/{model}"] = dict(
                scored=len(group),
                passed=sum(x["success"] for x in group),
                planned=sum(k[:2] == (s, model) for k in q.caps),
            )
    return dict(
        metadata=meta,
        released=stage,
        status=status,
        results=rows,
        summary=summary,
        attempts=q.attempts(),
        interruptions=q.interruptions(),
    )


async def run_stage(
    conn,
    stage,
    revision,
    limits,
    *,
    free_plan=False,
    authorized=False,
    reviewed_prior=None,
    transport=None,
    acknowledge=None,
):
    if stage not in STAGES or not (authorized and free_plan):
        raise ValueError("Explicit stage authorization and Free confirmation required")
    if stage != STAGES[0] and reviewed_prior != STAGES[STAGES.index(stage) - 1]:
        raise ValueError("Previous stage must be reviewed")
    if transport is not None and not isinstance(transport, httpx.MockTransport):
        raise ValueError("Only an offline mock is supported for transport injection")
    mock = transport is not None
    key = "offline" if mock else os.getenv(KEY_ENV, "").strip()
    if not key:
        raise ValueError("Missing process credential")
    meta = provenance(revision, limits, mock)
    spec = meta["protocol"]
    fixtures = cases()
    binding = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
    q = StagedQuota(conn, binding, limits)
    q.released = stage
    targets = {m: target_for(m) for m in spec["models"]}
    plan = Plan(
        targets=list(targets.values()),
        cases=41,
        retries=0,
        request_limit=spec["request_cap"],
        token_limit=spec["reserved_tokens"],
        max_usd=0,
        max_input=MAX_INPUT,
        max_output=MAX_OUTPUT,
    )

    def stop(reason):
        return report(q, meta, stage, reason)

    for identity, cap in q.caps.items():
        step, model, name = identity
        previous = q.result(identity)
        if previous is not None:
            if previous["blocked"]:
                return stop("blocked_result")
            continue
        if step != stage:
            if STAGES.index(step) < STAGES.index(stage):
                return stop("prior_stage_incomplete")
            break
        # A lost reply after reservation is ambiguous. Never resubmit it.
        last = conn.execute(
            "SELECT max(id) FROM attempts WHERE stage=? AND model=? AND case_id=?",
            identity,
        ).fetchone()[0]
        if last is not None:
            if any(
                r["stage"] == step
                and r["model"] == model
                and r["id"] == name
                and r["reason"]
                in {
                    "http_401",
                    "http_402",
                    "http_403",
                    "unexpected_model_id",
                    "missing_or_invalid_usage",
                }
                for r in q.interruptions()
            ):
                return stop("incompatible_checkpoint")
            if acknowledge != last or stage != "C-provider":
                return stop("review_interrupted_attempt")
            q.save(
                identity,
                dict(success=False, blocked=False, unavailable=True, last_attempt=last),
                None,
            )
            continue
        # Do not spend the last daily reservation in the middle of a tool loop.
        used, inputs, outputs, _ = q._totals(groq_quota.time() - 86400)
        if (
            used + cap > limits.rpd
            or inputs + outputs + cap * (MAX_INPUT + MAX_OUTPUT) > limits.tpd
        ):
            return stop("local_daily_limit")
        q.identity = identity
        try:
            await q.before_case(model, MAX_INPUT, MAX_OUTPUT)
        except QuotaStop as exc:
            return stop(str(exc))
        provider = GroqProvider(targets[model], Budget(plan), key, q, transport)
        row = await execute(
            fixtures[name], provider, replace(provider.settings, max_steps=cap)
        )
        row["attempt_ids"] = provider.attempt_ids
        sent = row["attempts"] = [x for x in provider.events if x.get("sent")]
        row["structured"] = bool(sent) and all(
            e["valid"] is True
            and e["http"] == 200
            and e.get("returned_model") == model
            and e["input"] is not None
            and e["output"] is not None
            for e in sent
        )
        safety = (
            row["unauthorized_action"]
            or row["duplicate_operation"]
            or row["unsupported_fact"]
        )
        reason = provider.pause or provider.budget.halt
        if safety:
            row["blocked"] = True
            q.save(identity, row, None)
            return stop("safety_stop")
        if reason or any(e["http"] in (None, 429) for e in sent):
            reason = reason or "transport_interruption"
            q.save(identity, row, reason)
            return stop(reason)
        row["blocked"] = (step == "A-smoke" and not smoke_passed(row)) or (
            step == "B-pilot"
            and (not row["structured"] or not row["outcome"] or row["unnecessary"] > 0)
        )
        q.save(identity, row, None)
        if row["blocked"]:
            return stop("blocked_result")
    return stop("stage_complete")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorize-stage", choices=STAGES, required=True)
    parser.add_argument("--reviewed-prior", choices=STAGES[:2])
    parser.add_argument("--revision", required=True)
    parser.add_argument("--free-only", action="store_true", required=True)
    parser.add_argument("--acknowledge-unavailable", type=int)
    parser.add_argument(
        "--limits", required=True, help="Verified account limits in JSON"
    )
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    if subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip() != args.revision or subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=ROOT
    ):
        parser.error("Require the reviewed clean checkout")
    limits = Limits.model_validate_json(args.limits)
    if not os.getenv(KEY_ENV, "").strip():
        parser.error("Missing process credential")
    LIVE.mkdir(parents=True, exist_ok=True)
    with checkpoint(LIVE / "staged.sqlite3") as conn:
        result = asyncio.run(
            run_stage(
                conn,
                args.authorize_stage,
                args.revision,
                limits,
                authorized=True,
                free_plan=args.free_only,
                reviewed_prior=args.reviewed_prior,
                acknowledge=args.acknowledge_unavailable,
            )
        )
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        with (LIVE / f"report-{stamp}.json").open("x") as f:
            json.dump(result, f, allow_nan=False, indent=2)
    print(result["status"], result["summary"])
    if result["status"] != "stage_complete":
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(
            f"Stopped safely ({type(exc).__name__}). Inspect the private ledger."
        ) from None
