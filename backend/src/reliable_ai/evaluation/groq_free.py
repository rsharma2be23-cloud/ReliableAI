"""Resumable Groq Free-plan evaluation over the existing v2 decision cases."""

import argparse
import asyncio
import json
import os
import sqlite3
import subprocess
from contextlib import contextmanager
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
    sent = row["attempts"]
    return (
        row["success"]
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
    limits, conn, *, authorized=False, free_plan=False, revision, transport=None
):
    # Authentication alone cannot establish billing status.
    if not (authorized and free_plan):
        raise ValueError("Free plan confirmation and authorization are required")
    key = os.environ.get(KEY_ENV, "").strip()
    if not key:
        raise ValueError(f"{KEY_ENV} is missing in this process")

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
    quota = Quota(conn, revision, limits, TOTAL_REQUESTS)
    tasks = [case for case in corpus() if not case.actions]
    assert len(tasks) == benchmark.cases
    assert tasks[0].expected == ("lookup_order",)
    stop = None
    for stage, cases in (("smoke", tasks[:1]), ("panel", tasks)):
        for case in cases:
            for target in targets:
                identity = (stage, target.model, case.name)
                previous = quota.result(identity)
                if previous is not None:
                    if stage == "smoke" and not smoke_passed(previous):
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
                row = await execute(case, provider, provider.settings)
                attempts = [event for event in provider.events if event.get("sent")]
                row["attempts"] = attempts
                row["attempt_ids"] = provider.attempt_ids
                stop = provider.pause or budget.halt
                quota.save(identity, row, stop)
                if stage == "smoke" and not stop and not smoke_passed(row):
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
        "completed_panel_cases": sum(len(rows["panel"].get(m, [])) for m in MODELS),
        "summary": [
            progress_summary(t, rows["panel"].get(t.model, [])) for t in targets
        ],
        "rows": rows,
        "interrupted": quota.interruptions(),
        "attempt_ledger": quota.attempts(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("limits", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--confirm-free-plan", action="store_true")
    parser.add_argument("--authorize-free-run", action="store_true")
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
        with checkpoint(directory / "checkpoint.sqlite3") as conn:
            result = asyncio.run(
                run(limits, conn, authorized=True, free_plan=True, revision=revision)
            )
            name = datetime.now(timezone.utc).strftime("report-%Y%m%dT%H%M%S%fZ.json")
            with (directory / name).open("x", encoding="utf8") as output:
                json.dump(result, output, indent=2, allow_nan=False)
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
        raise SystemExit(
            "Check the limits file, clean revision, archive directory and checkpoint lock"
        ) from None
    print(
        f"{result['status']}: {result['completed_panel_cases']}/123 panel cases. {name}"
    )
    if result["status"] != "complete":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
