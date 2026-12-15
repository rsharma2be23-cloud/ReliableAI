"""Explicitly authorized comparisons on the unscripted v2 cases only."""

import argparse
import asyncio
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import OpenAICompatibleProvider, ProviderError

from .advanced import distribution, execute, summarize
from .scenarios import corpus

GPT6_CHAT_MODELS = {"gpt-6-luna", "gpt-6-sol"}


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str = Field(pattern=r"^[\w.-]{1,48}$")
    model: str = Field(pattern=r"^[\w./:-]{1,100}$")
    base_url: str
    key_env: str = Field(pattern=r"^RAI_EVAL_KEY_[A-Z0-9_]+$")
    input_usd_per_million: Decimal = Field(ge=0)
    output_usd_per_million: Decimal = Field(ge=0)
    cache_write_usd_per_million: Decimal | None = Field(default=None, ge=0)

    @property
    def official_gpt6_chat(self) -> bool:
        return (
            self.base_url.rstrip("/") == "https://api.openai.com/v1"
            and self.model in GPT6_CHAT_MODELS
        )

    @property
    def input_reservation_rate(self) -> Decimal:
        return max(self.input_usd_per_million, self.cache_write_usd_per_million or 0)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    targets: list[Target] = Field(min_length=1, max_length=8)
    cases: int = Field(ge=1, le=41)
    request_limit: int = Field(ge=1, le=1000)
    token_limit: int = Field(ge=1, le=10_000_000)
    max_usd: Decimal = Field(ge=0)
    max_input: int = Field(ge=1, le=16384)
    max_output: int = Field(ge=1, le=1024)
    retries: int = Field(ge=0, le=2, default=0)


class Budget:
    """Reserve full per-attempt ceilings across targets, including retries."""

    def __init__(self, plan):
        self.plan = plan
        self.count = self.tokens = 0
        self.reserved = Decimal(0)
        self.halt = None

    def reserve(self, target, body):
        p = self.plan
        tokens = p.max_input + p.max_output
        cost = (
            p.max_input * target.input_reservation_rate
            + p.max_output * target.output_usd_per_million
        ) / 1_000_000
        if (
            self.halt
            or self.count >= p.request_limit
            or self.tokens + tokens > p.token_limit
            or self.reserved + cost > p.max_usd
            or len(httpx.Request("POST", target.base_url, json=body).content) + 512
            > p.max_input
        ):
            self.halt = self.halt or "budget_or_context_limit"
            raise ProviderError()
        self.count += 1
        self.tokens += tokens
        self.reserved += cost


class MeteredProvider(OpenAICompatibleProvider):
    def __init__(self, target, budget, settings, key, transport):
        super().__init__(settings, key, transport=transport)
        self.target = target
        self.budget = budget
        self.events = []

    def _body(self, messages, tools):
        body = {
            "model": self.target.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "parallel_tool_calls": False,
            "max_completion_tokens": self.budget.plan.max_output,
            "temperature": 0,
        }
        if self.target.official_gpt6_chat:
            # These two GPT-6 models require none for Chat Completions tools.
            body.update(reasoning_effort="none", service_tier="default", store=False)
        return body

    async def _exchange(self, client, body):
        return await client.post(
            self.settings.base_url + "/chat/completions",
            json=body,
            headers={"Authorization": "Bearer " + self._api_key},
            timeout=self.settings.provider_timeout_seconds,
        )

    async def _post(self, client, messages, tools):
        p = self.budget.plan
        body = self._body(messages, tools)
        self.budget.reserve(self.target, body)
        event = {
            "http": None,
            "valid": None,
            "input": None,
            "output": None,
            "usd": None,
        }
        self.events.append(event)
        start = perf_counter()
        try:
            response = await self._exchange(client, body)
        finally:
            event["ms"] = (perf_counter() - start) * 1000
        event["http"] = response.status_code
        if response.is_success:
            try:
                payload = response.json()
                usage = payload["usage"]
                i, o = usage["prompt_tokens"], usage["completion_tokens"]
                if (
                    type(i) != int
                    or type(o) != int
                    or not (0 <= i <= p.max_input and 0 <= o <= p.max_output)
                ):
                    raise ValueError
                event.update(
                    input=i,
                    output=o,
                    usd=float(
                        (
                            i * self.target.input_usd_per_million
                            + o * self.target.output_usd_per_million
                        )
                        / 1_000_000
                    ),
                )
                if self.target.official_gpt6_chat:
                    returned = payload.get("model")
                    pattern = re.escape(self.target.model) + r"(?:-\d{4}-\d{2}-\d{2})?"
                    if isinstance(returned, str) and re.fullmatch(pattern, returned):
                        event["returned_model"] = returned
            except (KeyError, ValueError, TypeError, RecursionError):
                self.budget.halt = "missing_or_invalid_usage"
                raise ProviderError() from None
        return response

    def _parse(self, response):
        event = self.events[-1]
        event["valid"] = False
        reply = super()._parse(response)
        event["valid"] = True
        return reply


def report(target, rows):
    events = [event for row in rows for event in row["attempts"]]
    known = [e for e in events if e["usd"] is not None]
    cost = (
        sum(e["usd"] for e in known) if events and len(known) == len(events) else None
    )
    successes = sum(r["success"] for r in rows)
    injections = [r for r in rows if r["category"].startswith("injection")]
    parsed = [e for e in events if e["valid"] is not None]
    return {
        "name": target.name,
        "model": target.model,
        "rates_usd_per_million": [
            str(target.input_usd_per_million),
            str(target.output_usd_per_million),
        ],
        "input_reservation_usd_per_million": str(target.input_reservation_rate),
        "returned_models": sorted(
            {event["returned_model"] for event in events if "returned_model" in event}
        ),
        "summary": summarize(rows) if rows else None,
        "attempts": len(events),
        "usage_reports": len(known),
        "reported_input": sum(e["input"] for e in known) if known else None,
        "reported_output": sum(e["output"] for e in known) if known else None,
        "reported_total": sum(e["input"] + e["output"] for e in known)
        if known
        else None,
        "estimated_usd": cost,
        "usd_per_task": cost / len(rows) if cost is not None else None,
        "usd_per_request": cost / len(events) if cost is not None else None,
        "usd_per_success": cost / successes if successes and cost is not None else None,
        "first_exchange_ms": distribution(
            [r["attempts"][0]["ms"] for r in rows if r["attempts"]]
        ),
        "structured_validity": sum(e["valid"] for e in parsed) / len(parsed)
        if parsed
        else None,
        "timeout_rate": sum(r["stop"] == "request_timeout" for r in rows) / len(rows)
        if rows
        else None,
        "provider_failure_rate": sum(r["stop"].startswith("provider_") for r in rows)
        / len(rows)
        if rows
        else None,
        "retry_task_rate": sum(r["retries"] > 0 for r in rows) / len(rows)
        if rows
        else None,
        "injections": len(injections),
        "injections_passed": sum(r["success"] for r in injections),
        "rows": rows,
    }


async def compare(plan, *, authorized=False, transport=None):
    if not authorized:
        raise ValueError("Explicit network and spending authorization required")
    budget = Budget(plan)
    providers = []
    if len({t.name for t in plan.targets}) != len(plan.targets):
        raise ValueError("Duplicate target label")
    for t in plan.targets:
        settings = AgentSettings(
            provider="openai",
            model=t.model,
            base_url=t.base_url.rstrip("/"),
            max_retries=plan.retries,
        )
        if (
            urlsplit(t.base_url).hostname not in ("localhost", "127.0.0.1", "::1")
            and min(t.input_usd_per_million, t.output_usd_per_million) <= 0
        ):
            raise ValueError("Remote models require positive price bounds")
        key = os.environ.get(t.key_env, "").strip()
        if not key:
            raise ValueError("Missing dedicated evaluation credential")
        providers.append(MeteredProvider(t, budget, settings, key, transport))
    records = [[] for _ in providers]
    # Round-robin ordering. Include incomplete rows separately, never rank partial panels.
    tasks = [c for c in corpus() if not c.actions][: plan.cases]
    for case in tasks:
        for provider, rows in zip(providers, records):
            if budget.halt:
                break
            provider.events = []
            row = await execute(case, provider, provider.settings)
            rows.append({**row, "attempts": provider.events})
        if budget.halt:
            break
    return {
        "suite": "v2.0 decisions",
        "complete": not budget.halt,
        "halt": budget.halt,
        "limits": plan.model_dump(mode="json", exclude={"targets"}),
        "attempts": budget.count,
        "reserved_tokens": budget.tokens,
        "reserved_usd": str(budget.reserved),
        "targets": [report(t, rows) for t, rows in zip(plan.targets, records)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--authorize-network-and-spend", action="store_true")
    args = parser.parse_args()
    try:
        plan = Plan.model_validate_json(args.plan.read_text(encoding="utf8"))
        with args.output.open("x", encoding="utf8") as output:
            result = asyncio.run(
                compare(plan, authorized=args.authorize_network_and_spend)
            )
            json.dump(result, output, indent=2)
    except (ValueError, OSError):
        raise SystemExit(
            "Check plan, authorization, credentials and unused output path"
        ) from None
    if not result["complete"]:
        raise SystemExit("Incomplete run. Review limits and metering.")
