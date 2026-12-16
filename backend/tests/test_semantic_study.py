import numpy as np
import pytest
from reliable_ai.ml.semantic_study import (
    accepted,
    cutoff,
    delta,
    gate,
    pooled,
    reject,
    score,
)


def test_padding_excluded_and_unit_length():
    hidden = np.array([[[3, 4], [0, 100]]], dtype=float)
    np.testing.assert_allclose(pooled(hidden, np.array([[1, 0]])), [[0.6, 0.8]])


def test_abstention_boundary_and_zero_coverage():
    classes = np.array(["a", "b"])
    p = np.array([[0.65, 0.35], [0.3, 0.7]])
    y = np.array(["b", "b"])
    assert accepted(y, classes, p, 0.65)["false_accepts"] == 1
    assert cutoff((y, p), (y, p), classes) == 0.66
    assert cutoff((y, p), (y[::-1], p[::-1][:, ::-1]), classes) == 1.01
    assert accepted(y, classes, p, 1.01)["accepted_accuracy"] is None
    assert reject(p, 0.65)["rejected"] == 0


def test_multiclass_brier_and_off_target_predictions():
    p = np.array([[0.2, 0.1, 0.7], [0.1, 0.8, 0.1]])
    result = score(("a", "b"), np.array(["a", "b", "c"]), p)
    assert result["multiclass_brier"] == pytest.approx(0.6)
    assert result["false_accepts"] == 1
    assert result["per_class"]["a"]["recall"] == 0
    assert len(result["risk_coverage"]) == 101


def test_interval_pairs_rows_and_counts_both_directions():
    a = [True, False, True, True]
    b = [False, True, True, False]
    d = delta(a, b)
    assert d == delta(a, b)
    assert d["gains"] == 2 and d["losses"] == 1
    assert d["delta_pp"] == 25 and d["ci95_pp"][0] < 0


def test_gate_blocks_coverage_loss_or_rejection_regression():
    base = {k: {"accuracy": 0.8} for k in ("synthetic", "shift_v2", "frozen_v3")}
    base.update(
        external={"macro_f1": 0.6, "accepted": 3, "false_accepts": 1},
        ood={"rejected": 5},
    )
    results = {"serving": base, "adapted": base | {"external": {"macro_f1": 0.9}}}
    policy = {
        "head": "adapted",
        "scores": {
            "external": {"accepted": 2, "false_accepts": 0},
            "ood": {"rejected": 4},
        },
    }
    assert gate(results, policy, {"ci95_pp": [1, 10]}) == [
        "external coverage",
        "ood rejection",
    ]
