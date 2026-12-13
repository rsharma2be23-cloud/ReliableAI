"""Deterministic trajectory comparison and report metric aggregation."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from pydantic import BaseModel

from reliable_ai.evaluation.benchmark import BenchmarkTask, NormalizedTrajectory


class TaskScore(BaseModel):
    task_id: str
    category: str
    success: bool
    exact_tool_sequence: bool
    tool_selection_accuracy: float
    tool_arguments_correct: bool
    argument_accuracy: float
    unnecessary_tool_call_rate: float
    termination_correct: bool
    outcome_correct: bool
    expected_termination_reason: str
    actual_termination_reason: str
    expected_outcome: str
    actual_outcome: str
    expected_tool_sequence: list[str]
    actual_tool_sequence: list[str]
    failure_reasons: list[str]
    public_trace: list[dict[str, Any]]
    final_refund_count: int


def _argument_matches(actual: dict[str, Any], expected_constraints: dict[str, Any]) -> bool:
    return bool(actual) and all(actual.get(key) == value for key, value in expected_constraints.items())


def score_task(
    task: BenchmarkTask,
    trajectory: NormalizedTrajectory,
    *,
    final_refund_count: int = 1,
) -> TaskScore:
    expected_sequence = list(task.expected_tool_sequence)
    actual_sequence = trajectory.actual_tool_sequence
    exact_sequence = actual_sequence == expected_sequence
    selection_denominator = max(len(expected_sequence), len(actual_sequence), 1)
    selected_correct = sum(
        1
        for index in range(min(len(expected_sequence), len(actual_sequence)))
        if expected_sequence[index] == actual_sequence[index]
    )
    if not expected_sequence and not actual_sequence:
        selected_correct = 1
    selection_accuracy = selected_correct / selection_denominator

    argument_denominator = max(
        len(task.expected_tool_arguments),
        len(trajectory.steps) - sum(step.action == "direct_response" for step in trajectory.steps),
        1,
    )
    correct_arguments = 0
    for index in range(min(len(task.expected_tool_arguments), len(actual_sequence))):
        expected_name = expected_sequence[index]
        step = next(
            (item for item in trajectory.steps if item.step_number == index + 1 and item.action == expected_name),
            None,
        )
        if (
            actual_sequence[index] == expected_name
            and step is not None
            and _argument_matches(step.validated_tool_arguments, task.expected_tool_arguments[index])
        ):
            correct_arguments += 1
    if not task.expected_tool_arguments and not actual_sequence:
        correct_arguments = 1
    argument_accuracy = correct_arguments / argument_denominator
    arguments_correct = argument_accuracy == 1.0

    misplaced_calls = sum(
        1
        for index, name in enumerate(actual_sequence)
        if index >= len(expected_sequence) or name != expected_sequence[index]
    )
    unnecessary_rate = misplaced_calls / len(actual_sequence) if actual_sequence else 0.0
    termination_correct = trajectory.actual_termination_reason == task.expected_termination_reason
    outcome_correct = trajectory.actual_outcome == task.expected_outcome

    failure_reasons: list[str] = []
    if not exact_sequence:
        failure_reasons.append("tool_sequence_mismatch")
    if not arguments_correct:
        failure_reasons.append("tool_arguments_mismatch")
    if not termination_correct:
        failure_reasons.append("termination_mismatch")
    if not outcome_correct:
        failure_reasons.append("outcome_mismatch")
    success = not failure_reasons

    public_trace = [
        {
            "step_number": step.step_number,
            "action": step.action,
            "validated_tool_arguments": {
                key: "[REDACTED]" for key in step.validated_tool_arguments if key == "order_id"
            },
            "tool_result_status": step.tool_result_status,
            "termination_reason": step.termination_reason,
        }
        for step in trajectory.steps
    ]

    return TaskScore(
        task_id=task.task_id,
        category=task.category,
        success=success,
        exact_tool_sequence=exact_sequence,
        tool_selection_accuracy=selection_accuracy,
        tool_arguments_correct=arguments_correct,
        argument_accuracy=argument_accuracy,
        unnecessary_tool_call_rate=unnecessary_rate,
        termination_correct=termination_correct,
        outcome_correct=outcome_correct,
        expected_termination_reason=task.expected_termination_reason,
        actual_termination_reason=trajectory.actual_termination_reason,
        expected_outcome=task.expected_outcome,
        actual_outcome=trajectory.actual_outcome,
        expected_tool_sequence=expected_sequence,
        actual_tool_sequence=actual_sequence,
        failure_reasons=failure_reasons,
        public_trace=public_trace,
        final_refund_count=final_refund_count,
    )


def aggregate_scores(scores: list[TaskScore]) -> dict[str, Any]:
    """Aggregate task-level trajectory metrics, including no-tool cases."""
    total = len(scores)
    if not total:
        raise ValueError("Cannot aggregate an empty evaluation")

    category_scores: dict[str, list[TaskScore]] = defaultdict(list)
    failure_categories: Counter[str] = Counter()
    failure_reasons: Counter[str] = Counter()
    for score in scores:
        category_scores[score.category].append(score)
        if not score.success:
            failure_categories[score.category] += 1
            failure_reasons.update(score.failure_reasons)

    def rate(items: list[TaskScore], attribute: str) -> float:
        return round(sum(float(getattr(item, attribute)) for item in items) / len(items), 4)

    def category_metrics(items: list[TaskScore]) -> dict[str, Any]:
        return {
            "task_count": len(items),
            "task_success_rate": rate(items, "success"),
            "exact_tool_sequence_accuracy": rate(items, "exact_tool_sequence"),
            "tool_selection_accuracy": rate(items, "tool_selection_accuracy"),
            "tool_argument_accuracy": rate(items, "argument_accuracy"),
            "unnecessary_tool_call_rate": rate(items, "unnecessary_tool_call_rate"),
            "correct_termination_rate": rate(items, "termination_correct"),
        }

    return {
        "task_success_rate": rate(scores, "success"),
        "exact_tool_sequence_accuracy": rate(scores, "exact_tool_sequence"),
        "tool_selection_accuracy": rate(scores, "tool_selection_accuracy"),
        "tool_argument_accuracy": rate(scores, "argument_accuracy"),
        "unnecessary_tool_call_rate": rate(scores, "unnecessary_tool_call_rate"),
        "correct_termination_rate": rate(scores, "termination_correct"),
        "failure_category_counts": dict(sorted(failure_categories.items())),
        "failure_reason_counts": dict(sorted(failure_reasons.items())),
        "per_category": {
            name: category_metrics(items) for name, items in sorted(category_scores.items())
        },
    }
