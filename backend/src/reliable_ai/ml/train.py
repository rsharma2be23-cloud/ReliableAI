"""Train, select, evaluate, and serialize a reproducible intent baseline."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import joblib
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from reliable_ai.ml.dataset import PROJECT_ROOT
from reliable_ai.ml.download import SOURCE_REVISION, SOURCE_URL
from reliable_ai.ml.evaluation import evaluate_predictions

LICENSE = "CDLA-Sharing-1.0"
SEED = 42
MODEL_CONFIGURATION = {
    "tfidf": {"ngram_range": [1, 2], "min_df": 1, "max_features": 50000},
    "classifier": {"class": "LogisticRegression", "max_iter": 1000, "random_state": SEED},
    "baseline": {"class": "DummyClassifier", "strategy": "most_frequent"},
    "selection_metric": "macro_f1",
    "selection_split": "validation",
}


def _read_split(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    if not rows or any(not row.get("instruction") or not row.get("intent") for row in rows):
        raise ValueError(f"Split must contain non-empty instruction and intent values: {path}")
    return rows


def make_pipeline(seed: int = SEED) -> Pipeline:
    """Construct the fixed TF-IDF plus multinomial logistic baseline."""
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=50000),
            ),
            (
                "classifier",
                LogisticRegression(max_iter=1000, random_state=seed),
            ),
        ]
    )


def train_and_evaluate(
    data_dir: Path,
    output_dir: Path,
    *,
    seed: int = SEED,
) -> dict[str, Any]:
    """Select with validation, then compare baseline and selected model on test."""
    splits = {name: _read_split(data_dir / f"{name}.csv") for name in ("train", "validation", "test")}
    mapping_path = data_dir / "label_mapping.json"
    mappings = json.loads(mapping_path.read_text(encoding="utf-8"))
    intent_to_label = {str(key): int(value) for key, value in mappings["intent_to_label"].items()}

    train_x = [row["instruction"] for row in splits["train"]]
    train_y = [row["intent"] for row in splits["train"]]
    validation_x = [row["instruction"] for row in splits["validation"]]
    validation_y = [row["intent"] for row in splits["validation"]]
    test_x = [row["instruction"] for row in splits["test"]]
    test_y = [row["intent"] for row in splits["test"]]

    candidates: dict[str, Any] = {
        "dummy": DummyClassifier(strategy="most_frequent"),
        "tfidf_logistic_regression": make_pipeline(seed),
    }
    validation_results: dict[str, dict[str, Any]] = {}
    for name, estimator in candidates.items():
        estimator.fit(train_x, train_y)
        validation_results[name] = evaluate_predictions(
            validation_y,
            estimator.predict(validation_x),
            intent_to_label=intent_to_label,
        )

    # Select only from validation metrics; a tie favors the more informative model.
    selected_name = max(
        candidates,
        key=lambda name: (
            validation_results[name]["macro_f1"],
            validation_results[name]["accuracy"],
            name == "tfidf_logistic_regression",
        ),
    )

    # Retrain the chosen configuration with train + validation; the test split remains untouched.
    fit_x = train_x + validation_x
    fit_y = train_y + validation_y
    final_candidates = {
        "dummy": DummyClassifier(strategy="most_frequent").fit(fit_x, fit_y),
        "tfidf_logistic_regression": make_pipeline(seed).fit(fit_x, fit_y),
    }
    selected_model = final_candidates[selected_name]
    test_results = {
        name: evaluate_predictions(
            test_y, estimator.predict(test_x), intent_to_label=intent_to_label
        )
        for name, estimator in final_candidates.items()
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    model_path = output_dir / "intent_classifier.joblib"
    joblib.dump(selected_model, model_path)
    model_configuration = {
        **MODEL_CONFIGURATION,
        "classifier": {
            **MODEL_CONFIGURATION["classifier"],
            "random_state": seed,
        },
    }
    report: dict[str, Any] = {
        "dataset": {
            "source_url": SOURCE_URL,
            "source_revision": SOURCE_REVISION,
            "license": LICENSE,
            "input_column": "instruction",
            "target_column": "intent",
            "response_used_as_input": False,
        },
        "seed": seed,
        "split_sizes": {name: len(rows) for name, rows in splits.items()},
        "class_count": len(intent_to_label),
        "class_mapping": {
            "intent_to_label": intent_to_label,
            "label_to_intent": mappings["label_to_intent"],
        },
        "model_configuration": model_configuration,
        "validation_metrics": validation_results,
        "selected_model": selected_name,
        "test_metrics": test_results,
        "saved_model": str(model_path),
    }
    metadata_path = output_dir / "metadata.json"
    metadata_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data" / "processed")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "models")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    report = train_and_evaluate(args.data_dir, args.output_dir, seed=args.seed)
    aggregate_metrics = ("accuracy", "macro_f1", "weighted_f1")
    summary = {
        "selected_model": report["selected_model"],
        "split_sizes": report["split_sizes"],
        "class_count": report["class_count"],
        "validation_metrics": {
            name: {key: metrics[key] for key in aggregate_metrics}
            for name, metrics in report["validation_metrics"].items()
        },
        "test_metrics": {
            name: {key: metrics[key] for key in aggregate_metrics}
            for name, metrics in report["test_metrics"].items()
        },
        "saved_model": report["saved_model"],
        "full_metrics_file": str(args.output_dir / "metadata.json"),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
