import asyncio
import json
from types import SimpleNamespace

from reliable_ai.evaluation.advanced import execute, score
from reliable_ai.evaluation.scenarios import corpus, LOOK


def test_matrix_is_versioned_and_distinct():
    cases = list(corpus())
    assert len({c.name for c in cases}) == len(cases) == 264
    assert sum(not c.actions for c in cases) == 41
    assert sum(c.recovery for c in cases) == 81


def test_isolated_replays_and_redaction():
    c = next(c for c in corpus() if c.name == "v2/request_refund/replay")
    for _ in range(2):
        row = asyncio.run(execute(c))
        assert row["success"] and row["delta_rows"] == 0
        assert row["statuses"][0] == "IDEMPOTENT_REPLAY"
        assert "CUST-" not in json.dumps(row) and "ORD-" not in json.dumps(row)


def test_wrong_facts_or_arguments_and_duplicate_writes_fail():
    case = next(iter(corpus()))
    s = case.state
    response = SimpleNamespace(
        assistant_message="Order delivered USD 25",
        execution_trace=[],
        termination_reason="completed",
        fallback_reason=None,
        requires_fallback=True,
        agent_steps=1,
        provider_retries=0,
        tool_calls=1,
    )
    before = {(s.order, s.customer, "a", 4999)}
    row = score(
        case,
        response,
        [(LOOK, "wrong", s.customer, None)],
        before,
        before | {(s.order, s.customer, "b", 4999)},
    )
    assert row["unsupported_fact"] and not row["grounded"]
    assert row["exact_sequence"] and not row["arguments"] and not row["success"]
    assert row["unauthorized_action"] and row["duplicate_operation"]
