"""Run the local trajectory benchmark with isolated SQLite fixtures."""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import FakeProvider, ProviderError, ProviderReply, ToolCall, build_provider
from reliable_ai.agent.service import AgentOrchestrator
from reliable_ai.database.connection import DatabaseError, DemoDatabase, PROJECT_ROOT
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.evaluation.benchmark import (
    Benchmark,
    BenchmarkTask,
    load_benchmark,
    normalize_trajectory,
)
from reliable_ai.evaluation.trajectory import TaskScore, aggregate_scores, score_task


class ScenarioFakeProvider:
    """Deterministic FakeProvider wrapper for benchmarked failure scenarios."""

    def __init__(self, behavior: str, delegate=None) -> None:
        self.behavior = behavior
        self.delegate = delegate or FakeProvider()
        self.selected_calls: list[tuple[str, dict[str, Any]]] = []
        self._repeat_call: ToolCall | None = None
        self._call_count = 0

    async def complete(self, messages, tools, *, timeout_seconds: float) -> ProviderReply:
        if self.behavior == "provider_failure":
            raise ProviderError("provider_error")
        if self.behavior == "provider_timeout":
            raise ProviderError("provider_timeout")
        if self.behavior == "repeat_tool_call" and self._repeat_call is not None:
            reply = ProviderReply(tool_call=self._repeat_call)
        else:
            reply = await self.delegate.complete(
                messages,
                tools,
                timeout_seconds=timeout_seconds,
            )
            if self.behavior == "repeat_tool_call" and reply.tool_call is not None:
                self._repeat_call = reply.tool_call
        self._call_count += 1
        if reply.tool_call is not None:
            self.selected_calls.append(
                (reply.tool_call.name, self._arguments_dict(reply.tool_call.arguments))
            )
        return reply

    @staticmethod
    def _arguments_dict(raw: Any) -> dict[str, Any]:
        try:
            arguments = json.loads(raw) if isinstance(raw, str) else raw
            return arguments if isinstance(arguments, dict) else {}
        except (json.JSONDecodeError, TypeError, RecursionError):
            return {}


class EvaluationDatabase(DemoDatabase):
    """Per-task database that can inject a safe local operation failure."""

    fail_operations = False

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[Any]:
        if self.fail_operations:
            raise DatabaseError("Injected evaluation fixture failure")
        with super().transaction(immediate=immediate) as connection:
            yield connection


async def run_task(task: BenchmarkTask, *, delegate=None, observations=None, settings=None) -> TaskScore:
    """Run one task with a newly seeded and discarded SQLite database."""
    with tempfile.TemporaryDirectory(prefix=f"reliableai-{task.task_id.lower()}-") as directory:
        database = EvaluationDatabase(Path(directory) / "orders.sqlite3")
        seed_demo_data(database)
        initial_order_count = database.count_rows("orders")
        initial_refund_count = database.count_rows("refunds")
        if task.provider_behavior == "tool_failure":
            database.fail_operations = True

        provider = ScenarioFakeProvider(task.provider_behavior, delegate)
        settings = settings or AgentSettings()
        if task.max_tool_calls is not None:
            from dataclasses import replace
            settings = replace(settings, max_tool_calls=task.max_tool_calls)
        agent = AgentOrchestrator(provider=provider, database=database, settings=settings)
        confidence = task.intent_confidence
        intent = {
            "predicted_intent": task.expected_intent or "general_support",
            "confidence": confidence,
            "confidence_threshold": 0.65,
            "requires_fallback": confidence < 0.65,
        }
        response = await agent.run(
            text=task.user_message,
            customer_id=task.customer_id,
            idempotency_key=f"evaluation-{task.task_id}",
            intent=intent,
        )
        database.fail_operations = False
        if observations is not None:
            observations.append({
                "task_id": task.task_id,
                "fallback": response.fallback_reason,
                "low_confidence": response.requires_fallback,
                "termination": response.termination_reason,
                "latencies": [s.provider_ms for s in response.execution_trace if s.provider_ms is not None],
                "tokens": [s.total_tokens for s in response.execution_trace if s.total_tokens is not None],
            })
        final_refund_count = database.count_rows("refunds")
        if initial_order_count != 5 or initial_refund_count != 1:
            raise RuntimeError("Evaluation database fixture was not reset to its seeded state")
        trajectory = normalize_trajectory(task, response, provider.selected_calls)
        return score_task(task, trajectory, final_refund_count=final_refund_count)


async def run_benchmark(benchmark: Benchmark, *, delegate=None, settings=None, normal_only=False) -> dict[str, Any]:
    observations = []
    tasks = [t for t in benchmark.tasks if not normal_only or t.provider_behavior == "normal"]
    scores = [await run_task(t, delegate=delegate, observations=observations, settings=settings) for t in tasks]
    latencies = [v for item in observations for v in item["latencies"]]
    tokens = [v for item in observations for v in item["tokens"]]
    metrics = aggregate_scores(scores)
    failures = [score for score in scores if not score.success]
    return {
        "benchmark_version": benchmark.benchmark_version,
        "benchmark_description": benchmark.description,
        "run_timestamp": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        "task_count": len(scores),
        "evaluation_harness": {
            "provider": type(delegate).__name__ if delegate is not None else "deterministic fake provider",
            "normal_only": normal_only,
            "intent_signal": "fixed benchmark fixture signal; this run does not measure classifier quality",
            "database_isolation": "fresh seeded temporary SQLite database per task",
        },
        "metrics": metrics,
        "telemetry": {
            "provider_calls": len(latencies),
            "mean_provider_ms": sum(latencies) / len(latencies) if latencies else None,
            "reported_tokens": sum(tokens) if tokens else None,
            "calls_with_usage": len(tokens),
            "error_tasks": sum(o["termination"] != "completed" or o["fallback"] == "tool_failure" for o in observations),
            "fallback_tasks": sum(o["fallback"] is not None for o in observations),
            "low_confidence_tasks": sum(o["low_confidence"] for o in observations),
        },
        "observations": observations,
        "task_results": [score.model_dump() for score in scores],
        "failure_examples": [
            {
                "task_id": score.task_id,
                "category": score.category,
                "failure_reasons": score.failure_reasons,
                "expected_tool_sequence": score.expected_tool_sequence,
                "actual_tool_sequence": score.actual_tool_sequence,
                "expected_termination_reason": score.expected_termination_reason,
                "actual_termination_reason": score.actual_termination_reason,
                "expected_outcome": score.expected_outcome,
                "actual_outcome": score.actual_outcome,
            }
            for score in failures[:10]
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    lines = [
        "# ReliableAI Agent Trajectory Evaluation",
        "",
        f"- Benchmark version: `{report['benchmark_version']}`",
        f"- Run timestamp (UTC): `{report['run_timestamp']}`",
        f"- Tasks: **{report['task_count']}**",
        f"- Provider: {report['evaluation_harness']['provider']}",
        f"- Intent signal: {report['evaluation_harness']['intent_signal']}",
        "",
        "## Overall metrics",
        "",
        "| Metric | Score |",
        "| --- | ---: |",
    ]
    for name in (
        "task_success_rate",
        "exact_tool_sequence_accuracy",
        "tool_selection_accuracy",
        "tool_argument_accuracy",
        "unnecessary_tool_call_rate",
        "correct_termination_rate",
    ):
        lines.append(f"| {name} | {metrics[name]:.1%} |")
    lines.extend(["", "## Results by category", "", "| Category | Tasks | Success | Sequence | Selection | Arguments | Unnecessary calls | Termination |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for category, values in metrics["per_category"].items():
        lines.append(
            f"| {category} | {values['task_count']} | {values['task_success_rate']:.1%} "
            f"| {values['exact_tool_sequence_accuracy']:.1%} | {values['tool_selection_accuracy']:.1%} "
            f"| {values['tool_argument_accuracy']:.1%} | {values['unnecessary_tool_call_rate']:.1%} "
            f"| {values['correct_termination_rate']:.1%} |"
        )
    lines.extend(["", "## Failure counts", ""])
    if metrics["failure_category_counts"]:
        lines.extend(f"- `{name}`: {count}" for name, count in metrics["failure_category_counts"].items())
    else:
        lines.append("No failed tasks.")
    lines.extend(["", "## Failure examples", ""])
    if report["failure_examples"]:
        for failure in report["failure_examples"]:
            lines.append(
                f"- `{failure['task_id']}` ({failure['category']}): "
                f"{', '.join(failure['failure_reasons'])}; expected tools "
                f"`{failure['expected_tool_sequence']}`, got `{failure['actual_tool_sequence']}`."
            )
    else:
        lines.append("No failure examples.")
    lines.extend(
        [
            "",
            "## Execution measurements",
            "",
            *[f"- {key}: {value if value is not None else 'unreported'}" for key, value in report["telemetry"].items()],
            "",
            "> This synthetic benchmark uses fixture intents and fictional orders. Injected failures are excluded from paired comparisons.",
            "",
        ]
    )
    return "\n".join(lines)


def write_reports(report: dict[str, Any], output_directory: Path) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.fromisoformat(report["run_timestamp"]).strftime("%Y%m%dT%H%M%S%fZ")
    json_path = output_directory / f"agent-evaluation-{timestamp}.json"
    markdown_path = output_directory / f"agent-evaluation-{timestamp}.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, markdown_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ReliableAI agent trajectories offline.")
    parser.add_argument("--benchmark", type=Path, help="Optional benchmark JSON override")
    parser.add_argument("--compare-live", action="store_true", help="Send normal synthetic tasks to the configured paid provider")
    parser.add_argument("--check", action="store_true", help="Fail if any deterministic task fails")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "reports" / "agent_evaluation",
    )
    args = parser.parse_args()
    benchmark = load_benchmark(args.benchmark)
    report = asyncio.run(run_benchmark(benchmark))
    json_path, markdown_path = write_reports(report, args.output_dir)
    if args.compare_live:
        settings = AgentSettings.from_environment()
        live = build_provider(settings)
        if isinstance(live, FakeProvider):
            parser.error("Live comparison requires explicit openai mode and a key")
        for label, delegate in (("fake", FakeProvider()), ("live", live)):
            paired = asyncio.run(run_benchmark(benchmark, delegate=delegate, settings=settings, normal_only=True))
            print(label, write_reports(paired, args.output_dir / label), paired["metrics"]["task_success_rate"])
    print(
        json.dumps(
            {
                "benchmark_version": report["benchmark_version"],
                "task_count": report["task_count"],
                "metrics": report["metrics"],
                "json_report": str(json_path),
                "markdown_report": str(markdown_path),
            },
            indent=2,
        )
    )


    if args.check and report["metrics"]["task_success_rate"] != 1:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
