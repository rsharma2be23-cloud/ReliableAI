"""Fast deterministic checks for the offline comparison."""

import numpy as np
import pytest
from reliable_ai.ml.robustness import exclude, overlaps, proba, select, summarize
from reliable_ai.ml.shift_cases import SHIFT_V2, UNRELATED_V2


def test_preserve_reserved_and_block_near_copies():
    holdout = [("Find my shipment and provide a status update", "lookup")]
    texts = [
        "Find MY shipment and provide a status update!!",
        "find my shipment and provide a status update now",
        "delete profile",
    ]
    rows = [(x, "label") for x in texts]
    assert overlaps(texts, [holdout[0][0]]) == [True, True, False]
    assert exclude(rows, holdout) == rows[-1:]
    assert len(holdout) == 1
    assert len(SHIFT_V2) == 27 and all(len(pair) == 2 for pair in SHIFT_V2.values())
    assert len(UNRELATED_V2) == 8


def test_metrics_include_predictions_outside_true_classes():
    score = summarize(
        ["a", "b"], ["a", "b", "c"], np.array([[0.65, 0.25, 0.1], [0.2, 0.3, 0.5]])
    )
    assert score["accepted"] == score["fallback"] == 1
    assert score["accuracy"] == 0.5 and score["accepted_accuracy"] == 1
    assert score["per_class"]["b"]["recall"] == 0
    assert score["macro_f1"] == score["weighted_f1"] == 0.5
    assert score["ece10"] == pytest.approx(0.425)
    assert (
        summarize(["a"], ["a", "b"], np.array([[0.6, 0.4]]))["accepted_accuracy"]
        is None
    )


def test_dev_selection_and_calibrated_probabilities():
    def split(words):
        return [
            (f"{fruit} {word}", fruit)
            for fruit in ("pear", "plum", "grape")
            for word in words
        ]

    candidates, winner, scores, temperature = select(
        split(["orange", "red", "blue"]), split(["yellow"]), split(["green"])
    )
    assert scores[winner] == max(scores.values()) and temperature > 0
    model = candidates[winner]
    probabilities = proba(model, ["grape white"], temperature)
    assert probabilities.sum() == pytest.approx(1)
    assert model.classes_[probabilities.argmax()] == "grape"
