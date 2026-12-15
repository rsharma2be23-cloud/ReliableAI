"""Resumable Groq Free-plan evaluation over the existing v2 decision cases."""

import argparse
import ast
import asyncio
import json
import os
import sqlite3
import subprocess
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import ProviderError

from .advanced import execute
from .compare import Budget, MeteredProvider, Plan, Target, report
from .groq_quota import Quota, QuotaStop
from .scenarios import corpus

ENDPOINT = "https://api.groq.com/openai/v1"
MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b")
KEY_ENV = "RAI_EVAL_KEY_GROQ"
MAX_INPUT = 3072
MAX_OUTPUT = 768
TOTAL_REQUESTS = 504  # 3 models x (1 smoke + 41 decisions) x 4 steps
LEGACY_SMOKE_REVISION = "c5ffec55603da9aa83ae93416ffcc66e12c1bebf"
MODES = ("full", "qwen-diagnostic", "oss-only")

ERROR_CODES = frozenset(
    {
        "tool_use_failed",
        "json_validate_failed",
        "invalid_request_error",
        "invalid_value",
        "invalid_parameter",
        "unsupported_parameter",
        "unsupported_value",
        "model_not_found",
        "model_decommissioned",
        "context_length_exceeded",
        "rate_limit_exceeded",
        "insufficient_quota",
        "invalid_api_key",
        "authentication_error",
        "permission_error",
        "server_error",
        "billing_hard_limit_reached",
    }
)
REQUEST_FIELDS = (
    "reasoning_format",
    "reasoning_effort",
    "include_reasoning",
    "temperature",
    "parallel_tool_calls",
    "tools",
    "tool_choice",
    "max_completion_tokens",
    "service_tier",
    "model",
    "messages",
)


def safe_error(response):
    """Extract allowlisted metadata, with no raw provider text or failed generation."""
    try:
        error = response.json().get("error")
    except (AttributeError, ValueError, RecursionError):
        error = None
    if not isinstance(error, dict):
        return {"code": "unclassified"}
    diagnostic = {}
    for field in ("code", "type"):
        value = error.get(field)
        diagnostic[field] = (
            value if isinstance(value, str) and value in ERROR_CODES else "unclassified"
        )
    param = error.get("param")
    if isinstance(param, str):
        diagnostic["param"] = next(
            (
                field
                for field in REQUEST_FIELDS
                if param == field or param.startswith((field + ".", field + "["))
            ),
            None,
        )
    message = error.get("message")
    if isinstance(message, str):
        diagnostic["mentioned_fields"] = [
            field for field in REQUEST_FIELDS if field in message[:4096]
        ]
    diagnostic["failed_generation_present"] = error.get("failed_generation") is not None
    return diagnostic


class Limits(BaseModel):
    """Local shared ceilings. The operator lowers them to match dashboard limits."""

    model_config = ConfigDict(extra="forbid", strict=True)

    rpm: int = Field(ge=1, le=10)
    rpd: int = Field(ge=1, le=100)
    tpm: int = Field(ge=1, le=8000)
    tpd: int = Field(ge=1, le=200000)
    input_tpm: int | None = Field(default=None, ge=1, le=8000)
    output_tpm: int | None = Field(default=None, ge=1, le=8000)


@contextmanager
def checkpoint(path):
    # One writer across terminals and processes, including across quota sleeps.
    lock = path.with_suffix(".lock")
    with lock.open("x", encoding="ascii") as file:
        print(os.getpid(), file)
    try:
        connection = sqlite3.connect(path)
        try:
            yield connection
        finally:
            connection.close()
    finally:
        lock.unlink()


class GroqProvider(MeteredProvider):
    def __init__(self, target, budget, key, quota, transport):
        settings = AgentSettings(
            provider="openai",
            model=target.model,
            base_url=ENDPOINT,
            max_retries=0,
            request_timeout_seconds=30,
            provider_timeout_seconds=12,
        )
        super().__init__(target, budget, settings, key, transport)
        self.quota = quota
        self.pause = None
        self.attempt_ids = []

    def _body(self, messages, tools):
        body = super()._body(messages, tools)
        # Use the documented local-function wire format. The application validates
        # tool arguments regardless of the provider's JSON Schema enforcement.
        body["tools"] = [
            {
                **tool,
                "function": {
                    k: v for k, v in tool["function"].items() if k != "strict"
                },
            }
            for tool in tools
        ]
        body["reasoning_effort"] = "low"
        body["service_tier"] = "on_demand"
        if self.target.model.startswith("openai/"):
            body["include_reasoning"] = False
        else:
            body["reasoning_format"] = "hidden"
        return body

    async def _exchange(self, client, body):
        size = len(httpx.Request("POST", ENDPOINT, json=body).content) + 512
        try:
            attempt = await self.quota.reserve(size, MAX_OUTPUT)
        except QuotaStop as error:
            self.pause = str(error)
            raise ProviderError("provider_rate_limited") from None
        self.attempt_ids.append(attempt)
        # The HTTP timer excludes any local quota wait.
        self.events[-1]["sent"] = True
        started = self.quota.monotonic()
        try:
            response = await super()._exchange(client, body)
        finally:
            self.events[-1]["http_ms"] = (self.quota.monotonic() - started) * 1000
        self.events[-1]["http"] = response.status_code
        if not response.is_success:
            self.events[-1]["provider_error"] = safe_error(response)
        self.quota.observe(response, self.target.model)
        if response.status_code in (401, 402, 403, 429):
            self.pause = f"http_{response.status_code}"
        if response.is_success:
            try:
                returned = response.json().get("model")
            except (AttributeError, ValueError):
                returned = None
            if returned == self.target.model:
                self.events[-1]["returned_model"] = returned
            else:
                self.pause = "unexpected_model_id"
                raise ProviderError()
        return response

    async def _post(self, client, messages, tools):
        before = len(self.attempt_ids)
        try:
            return await super()._post(client, messages, tools)
        finally:
            if len(self.attempt_ids) > before:
                event = self.events[-1]
                self.quota.settle(self.attempt_ids[-1], event["input"], event["output"])


def smoke_passed(row):
    sent = row.get("attempts", [])
    return (
        row.get("success")
        and row["calls"] == 1
        and row["delta_rows"] == 0
        and len(sent) == 2
        and all(
            event["http"] == 200
            and event["valid"] is True
            and event["input"] is not None
            and event.get("returned_model")
            for event in sent
        )
    )


def progress_summary(target, rows):
    result = report(target, rows)
    result.pop("rows")
    for field in (
        "estimated_usd",
        "usd_per_task",
        "usd_per_request",
        "usd_per_success",
        "rates_usd_per_million",
        "input_reservation_usd_per_million",
    ):
        result.pop(field)
    return result


async def run(
    limits,
    conn,
    *,
    authorized=False,
    free_plan=False,
    revision,
    transport=None,
    mode="full",
    reviewed_from=None,
):
    # Authentication alone cannot establish billing status.
    if not (authorized and free_plan):
        raise ValueError("Free plan confirmation and authorization are required")
    key = os.environ.get(KEY_ENV, "").strip()
    if not key:
        raise ValueError(f"{KEY_ENV} is missing in this process")
    if mode not in MODES:
        raise ValueError("Unknown Groq evaluation mode")

    targets = [
        Target(
            name=name,
            model=model,
            base_url=ENDPOINT,
            key_env=KEY_ENV,
            input_usd_per_million=0,
            output_usd_per_million=0,
        )
        for name, model in zip(("oss-120b", "oss-20b", "qwen-27b"), MODELS)
    ]
    benchmark = Plan(
        targets=targets,
        cases=41,
        retries=0,
        request_limit=TOTAL_REQUESTS,
        token_limit=TOTAL_REQUESTS * (MAX_INPUT + MAX_OUTPUT),
        max_usd=0,
        max_input=MAX_INPUT,
        max_output=MAX_OUTPUT,
    )
    quota = Quota(conn, revision, limits, TOTAL_REQUESTS, reviewed_from=reviewed_from)
    tasks = [case for case in corpus() if not case.actions]
    assert len(tasks) == benchmark.cases
    assert tasks[0].expected == ("lookup_order",)
    smoke_id = tasks[0].name
    recheck = quota.result(("qwen_recheck", MODELS[-1], smoke_id))
    panel_stage = "oss_panel" if mode == "oss-only" else "panel"
    panel_targets = targets[:2] if mode == "oss-only" else targets
    stages = [("smoke", tasks[:1], panel_targets), (panel_stage, tasks, panel_targets)]
    if mode == "qwen-diagnostic":
        previous_qwen = quota.result(("smoke", MODELS[-1], smoke_id))
        if (
            previous_qwen is None
            or smoke_passed(previous_qwen)
            or not all(
                smoke_passed(quota.result(("smoke", model, smoke_id)) or {})
                for model in MODELS[:2]
            )
        ):
            raise ValueError(
                "Qwen recheck requires the original failed Qwen smoke and two passed OSS smokes"
            )
        stages = [("qwen_recheck", tasks[:1], targets[-1:])]
    elif mode == "oss-only" and (recheck is None or smoke_passed(recheck)):
        raise ValueError(
            "Separate OSS panel requires a completed unsuccessful Qwen recheck"
        )

    stop = None
    for stage, cases, arms in stages:
        gate = stage in ("smoke", "qwen_recheck")
        for case in cases:
            for target in arms:
                identity = (stage, target.model, case.name)
                previous = quota.result(identity)
                if (
                    stage == "smoke"
                    and target.model == MODELS[-1]
                    and recheck is not None
                ):
                    previous = recheck
                if previous is not None:
                    if gate and not smoke_passed(previous):
                        stop = "smoke_failed"
                        break
                    continue
                quota.identity = identity
                try:
                    await quota.before_case(target.model, MAX_INPUT, MAX_OUTPUT)
                except QuotaStop as error:
                    stop = str(error)
                    break
                budget = Budget(benchmark)
                provider = GroqProvider(target, budget, key, quota, transport)
                settings = (
                    replace(provider.settings, max_steps=2)
                    if stage == "qwen_recheck"
                    else provider.settings
                )
                row = await execute(case, provider, settings)
                attempts = [event for event in provider.events if event.get("sent")]
                row["attempts"] = attempts
                row["attempt_ids"] = provider.attempt_ids
                stop = provider.pause or budget.halt
                quota.save(identity, row, stop)
                if gate and not stop and not smoke_passed(row):
                    stop = "smoke_failed"
                if stop:
                    break
            if stop:
                break
        if stop:
            break

    rows = quota.rows()
    return {
        "revision": revision,
        "revision_history": quota.revisions(),
        "mode": mode,
        "suite": "v2.0 decisions",
        "endpoint": ENDPOINT,
        "reported_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": stop or "complete",
        "billing": "Free plan attested by operator",
        "live": transport is None,
        "limits": limits.model_dump(),
        "temperature": 0,
        "reasoning_effort": "low",
        "retries": 0,
        "max_input_estimate": MAX_INPUT,
        "max_completion_tokens": MAX_OUTPUT,
        "panel_stage": panel_stage,
        "planned_panel_cases": len(tasks) * len(panel_targets)
        if mode != "qwen-diagnostic"
        else 0,
        "completed_panel_cases": sum(
            len(rows[panel_stage].get(t.model, [])) for t in panel_targets
        ),
        "summary": [
            progress_summary(t, rows[panel_stage].get(t.model, []))
            for t in panel_targets
        ],
        "rows": rows,
        "interrupted": quota.interruptions(),
        "attempt_ledger": quota.attempts(),
    }


def reviewed_checkpoint_revision(conn, revision):
    """Allow only the reviewed transition from the original smoke revision."""
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='protocol'"
    ).fetchone()
    if not table:
        return None
    saved = conn.execute("SELECT revision FROM protocol WHERE id=1").fetchone()
    if saved != (LEGACY_SMOKE_REVISION,) or revision == LEGACY_SMOKE_REVISION:
        return None
    module = "backend/src/reliable_ai/evaluation/groq_free.py"
    changed = subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            LEGACY_SMOKE_REVISION,
            revision,
            "--",
            "backend/src",
            "backend/pyproject.toml",
            "backend/requirements.lock",
        ],
        text=True,
    ).splitlines()
    if set(changed) - {module, "backend/src/reliable_ai/evaluation/groq_quota.py"}:
        raise ValueError("The historical smoke's application or dependencies changed")

    def smoke_config(ref):
        tree = ast.parse(
            subprocess.check_output(["git", "show", f"{ref}:{module}"], encoding="utf8")
        )
        provider = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "GroqProvider"
        )
        methods = [
            node
            for node in provider.body
            if isinstance(node, ast.FunctionDef) and node.name in {"__init__", "_body"}
        ]
        config = {"ENDPOINT", "MODELS", "MAX_INPUT", "MAX_OUTPUT"}
        constants = [
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id in config
                for target in node.targets
            )
        ]
        return [ast.dump(node) for node in methods + constants]

    if smoke_config(LEGACY_SMOKE_REVISION) != smoke_config(revision):
        raise ValueError("Groq smoke request settings changed")
    return LEGACY_SMOKE_REVISION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("limits", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--confirm-free-plan", action="store_true")
    parser.add_argument("--authorize-free-run", action="store_true")
    parser.add_argument("--mode", choices=MODES, default="full")
    args = parser.parse_args()
    if not (args.confirm_free_plan and args.authorize_free_run):
        parser.error("Confirm the Free plan and explicitly authorize the run")
    if not os.environ.get(KEY_ENV, "").strip():
        parser.error(f"{KEY_ENV} is absent in this terminal")
    try:
        limits = Limits.model_validate_json(args.limits.read_text(encoding="utf-8-sig"))
        # A resume must use the same committed protocol.
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip()
        if subprocess.check_output(["git", "status", "--porcelain"], text=True).strip():
            raise ValueError("Use a clean checkout")
        directory = args.directory.resolve(strict=True)
        if args.mode != "full" and not (directory / "checkpoint.sqlite3").is_file():
            raise ValueError("Use the existing live checkpoint")
        with checkpoint(directory / "checkpoint.sqlite3") as conn:
            previous = reviewed_checkpoint_revision(conn, revision)
            result = asyncio.run(
                run(
                    limits,
                    conn,
                    authorized=True,
                    free_plan=True,
                    revision=revision,
                    mode=args.mode,
                    reviewed_from=previous,
                )
            )
            name = datetime.now(timezone.utc).strftime("report-%Y%m%dT%H%M%S%fZ.json")
            with (directory / name).open("x", encoding="utf8") as output:
                json.dump(result, output, indent=2, allow_nan=False)
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
        raise SystemExit(
            "Check the limits file, clean revision, archive directory and checkpoint lock"
        ) from None
    if args.mode == "qwen-diagnostic":
        rows = result["rows"]["qwen_recheck"].get(MODELS[-1], [])
        if not rows:
            rows = [
                item["row"]
                for item in result["interrupted"]
                if item["stage"] == "qwen_recheck"
            ]
        if rows:
            for event in rows[-1]["attempts"]:
                diagnostics = event.get("provider_error", {})
                print(f"Qwen HTTP {event['http']} {json.dumps(diagnostics)}")
        print(f"{result['status']}: Qwen diagnostic. {name}")
    else:
        print(
            f"{result['status']}: {result['completed_panel_cases']}/"
            f"{result['planned_panel_cases']} {result['panel_stage']} cases. {name}"
        )
    if result["status"] != "complete":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
