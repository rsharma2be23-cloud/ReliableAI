"""Metrics shared by validation selection and held-out test reporting."""

from __future__ import annotations

from typing import Sequence

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix


def evaluate_predictions(
    actual: Sequence[str],
    predicted: Sequence[str],
    *,
    intent_to_label: dict[str, int],
) -> dict[str, object]:
    """Return stable aggregate, per-intent, and confusion matrix metrics."""
    intents = [intent for intent, _ in sorted(intent_to_label.items(), key=lambda pair: pair[1])]
    details = classification_report(
        actual,
        predicted,
        labels=intents,
        target_names=intents,
        output_dict=True,
        zero_division=0,
    )
    per_intent = {
        intent: {
            metric: float(details[intent][metric])
            for metric in ("precision", "recall", "f1-score", "support")
        }
        for intent in intents
    }
    return {
        "accuracy": float(accuracy_score(actual, predicted)),
        "macro_f1": float(details["macro avg"]["f1-score"]),
        "weighted_f1": float(details["weighted avg"]["f1-score"]),
        "per_intent": per_intent,
        "confusion_matrix": confusion_matrix(actual, predicted, labels=intents).tolist(),
        "confusion_matrix_labels": intents,
    }
