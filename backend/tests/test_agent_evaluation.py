import asyncio
import json

import pytest
from pydantic import ValidationError

from reliable_ai.evaluation.benchmark import (
    Benchmark,
    BenchmarkTask,
    NormalizedStep,
    NormalizedTrajectory,
    load_benchmark,
)
from reliable_ai.evaluation.runner import run_benchmark, write_reports
from reliable_ai.evaluation.trajectory import aggregate_scores, score_task


def make_task(**updates):
    values = {
        "task_id": "RAT-901",
        "category": "order_lookup",
        "user_message": "Look up ORD-DEMO-1001",
        "customer_id": "CUST-DEMO-ALPHA",
        "order_id": "ORD-DEMO-1001",
        "expected_tool_sequence": ["lookup_order"],
        "expected_tool_arguments": [{"order_id": "ORD-DEMO-1001"}],
        "expected_termination_reason": "completed",
        "expected_outcome": "success",
    }
    values.update(updates)
    return BenchmarkTask.model_validate(values)


def make_trajectory(
    *,
    actions=("lookup_order",),
    arguments=None,
    termination="completed",
    outcome="success",
):
    arguments = arguments or [{"order_id": "ORD-DEMO-1001"}]
    steps = [
        NormalizedStep(
            step_number=index + 1,
            action=action,
            validated_tool_arguments=arguments[index] if index < len(arguments) else {},
            tool_result_status="ORDER_FOUND",
        )
        for index, action in enumerate(actions)
    ]
    if not actions:
        steps = [
            NormalizedStep(
                step_number=1,
                action="direct_response",
                tool_result_status="direct_response",
                termination_reason=termination,
            )
        ]
    return NormalizedTrajectory(
        task_id="RAT-901",
        steps=steps,
        actual_tool_sequence=list(actions),
        actual_termination_reason=termination,
        actual_outcome=outcome,
    )


def test_exact_matching_trajectory_is_successful():
    score = score_task(make_task(), make_trajectory())
    assert score.success is True
    assert score.exact_tool_sequence is True
    assert score.tool_arguments_correct is True
    assert score.termination_correct is True
    assert score.outcome_correct is True


def test_incorrect_tool_sequence_fails_trajectory():
    score = score_task(
        make_task(),
        make_trajectory(actions=("check_refund_eligibility",)),
    )
    assert score.success is False
    assert "tool_sequence_mismatch" in score.failure_reasons
    assert score.tool_selection_accuracy == 0


def test_incorrect_tool_arguments_fail_even_when_result_succeeds():
    score = score_task(
        make_task(),
        make_trajectory(arguments=[{"order_id": "ORD-DEMO-1005"}]),
    )
    assert score.outcome_correct is True
    assert score.tool_arguments_correct is False
    assert "tool_arguments_mismatch" in score.failure_reasons


def test_missing_expected_tool_call_fails():
    score = score_task(
        make_task(),
        make_trajectory(actions=(), arguments=[], outcome="direct_response"),
    )
    assert score.success is False
    assert score.exact_tool_sequence is False
    assert score.tool_arguments_correct is False


def test_unexpected_extra_tool_call_is_unnecessary_and_inaccurate():
    task = make_task(
        expected_tool_sequence=["lookup_order"],
        expected_tool_arguments=[{"order_id": "ORD-DEMO-1001"}],
    )
    trajectory = make_trajectory(
        actions=("lookup_order", "check_refund_eligibility"),
        arguments=[
            {"order_id": "ORD-DEMO-1001"},
            {"order_id": "ORD-DEMO-1001"},
        ],
    )
    score = score_task(task, trajectory)
    assert score.exact_tool_sequence is False
    assert score.tool_selection_accuracy == 0.5
    assert score.unnecessary_tool_call_rate == 0.5
    assert score.argument_accuracy == 0.5


def test_direct_answer_task_with_no_tool_calls_is_correct():
    task = make_task(
        category="direct_answer",
        user_message="Hello",
        order_id=None,
        expected_tool_sequence=[],
        expected_tool_arguments=[],
        expected_outcome="direct_response",
    )
    score = score_task(
        task,
        make_trajectory(actions=(), arguments=[], outcome="direct_response"),
    )
    assert score.success is True
    assert score.tool_selection_accuracy == 1
    assert score.tool_arguments_correct is True
    assert score.unnecessary_tool_call_rate == 0


def test_correct_and_incorrect_termination_reason_are_scored():
    assert score_task(make_task(), make_trajectory()).termination_correct is True
    wrong = score_task(
        make_task(),
        make_trajectory(termination="max_steps", outcome="limit_reached"),
    )
    assert wrong.termination_correct is False
    assert "termination_mismatch" in wrong.failure_reasons


def test_metric_aggregation_and_failure_categories():
    task = make_task()
    good = score_task(task, make_trajectory())
    bad = score_task(
        make_task(task_id="RAT-902", category="unauthorized_access"),
        make_trajectory(actions=("request_refund",), outcome="not_found"),
    )
    aggregate = aggregate_scores([good, bad])
    assert aggregate["task_success_rate"] == 0.5
    assert aggregate["exact_tool_sequence_accuracy"] == 0.5
    assert aggregate["failure_category_counts"] == {"unauthorized_access": 1}
    assert aggregate["failure_reason_counts"]["tool_sequence_mismatch"] == 1
    assert aggregate["per_category"]["order_lookup"]["task_count"] == 1


def test_benchmark_schema_version_count_and_invalid_records():
    benchmark = load_benchmark()
    assert benchmark.benchmark_version == "1.0.0"
    assert len(benchmark.tasks) == 50
    assert len({task.task_id for task in benchmark.tasks}) == 50
    with pytest.raises(ValidationError):
        Benchmark.model_validate(
            {
                "benchmark_version": "1.0.0",
                "description": "invalid duplicate task set",
                "tasks": [benchmark.tasks[0].model_dump()] * 50,
            }
        )
    with pytest.raises(ValidationError):
        make_task(expected_tool_arguments=[])


def test_evaluation_is_reproducible_and_database_state_isolated():
    benchmark = load_benchmark()
    first = asyncio.run(run_benchmark(benchmark))
    second = asyncio.run(run_benchmark(benchmark))
    assert first["metrics"] == second["metrics"]
    assert first["task_results"] == second["task_results"]
    assert first["task_count"] == 50
    successful_refund_tasks = [
        result
        for result in first["task_results"]
        if result["task_id"] in {"RAT-015", "RAT-017"}
    ]
    assert [result["actual_outcome"] for result in successful_refund_tasks] == [
        "success",
        "success",
    ]
    assert [result["final_refund_count"] for result in successful_refund_tasks] == [2, 2]
    report_text = json.dumps(first)
    assert "ORD-DEMO-1001" not in report_text
    assert "CUST-DEMO-ALPHA" not in report_text


def test_report_files_include_summary_and_redact_identifiers(tmp_path):
    report = asyncio.run(run_benchmark(load_benchmark()))
    json_path, markdown_path = write_reports(report, tmp_path)
    written = json_path.read_text(encoding="utf-8")
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "benchmark_version" in written
    assert "RAT-001" in written
    assert "ORD-DEMO-1001" not in written
    assert "CUST-DEMO-ALPHA" not in markdown
    assert "synthetic benchmark" in markdown.lower()
