import csv
import json

import joblib

from reliable_ai.ml.dataset import make_stratified_splits, save_prepared_data
from reliable_ai.ml.evaluation import evaluate_predictions
from reliable_ai.ml.train import train_and_evaluate


def sample_rows(rows_per_intent: int = 12) -> list[dict[str, str]]:
    intents = ("billing_help", "delivery_status", "refund_request", "update_account")
    return [
        {
            "instruction": f"Please help with {intent.replace('_', ' ')} request number {number}",
            "intent": intent,
        }
        for intent in intents
        for number in range(rows_per_intent)
    ]


def test_metric_generation_includes_aggregate_per_intent_and_confusion_matrix():
    result = evaluate_predictions(
        ["account", "delivery", "account", "delivery"],
        ["account", "account", "account", "delivery"],
        intent_to_label={"account": 0, "delivery": 1},
    )

    assert result["accuracy"] == 0.75
    assert 0 <= result["macro_f1"] <= 1
    assert 0 <= result["weighted_f1"] <= 1
    assert result["per_intent"]["delivery"]["recall"] == 0.5
    assert result["confusion_matrix"] == [[2, 0], [1, 1]]
    assert result["confusion_matrix_labels"] == ["account", "delivery"]


def test_training_selection_evaluation_and_joblib_round_trip(tmp_path):
    records = sample_rows(rows_per_intent=12)
    splits = make_stratified_splits(records, seed=42)
    data_dir = tmp_path / "processed"
    save_prepared_data(
        splits,
        data_dir,
        {
            "original_rows": len(records),
            "removed_rows": 0,
            "final_rows": len(records),
            "intent_classes": 4,
        },
        seed=42,
    )

    report = train_and_evaluate(data_dir, tmp_path / "models", seed=42)

    assert report["selected_model"] in {"dummy", "tfidf_logistic_regression"}
    assert report["split_sizes"] == {name: len(split) for name, split in splits.items()}
    assert set(report["test_metrics"]) == {"dummy", "tfidf_logistic_regression"}
    assert report["dataset"]["response_used_as_input"] is False
    assert "macro_f1" in report["test_metrics"][report["selected_model"]]
    assert (tmp_path / "models" / "metadata.json").is_file()

    loaded = joblib.load(tmp_path / "models" / "intent_classifier.joblib")
    with (data_dir / "test.csv").open("r", encoding="utf-8", newline="") as source:
        test_rows = list(csv.DictReader(source))
    predictions = loaded.predict([test_rows[0]["instruction"]])
    assert len(predictions) == 1
    metadata = json.loads((tmp_path / "models" / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["seed"] == 42
    assert metadata["dataset"]["license"] == "CDLA-Sharing-1.0"
    stored_mapping = json.loads((data_dir / "label_mapping.json").read_text(encoding="utf-8"))
    assert metadata["class_mapping"]["intent_to_label"] == stored_mapping["intent_to_label"]
    assert metadata["class_mapping"]["label_to_intent"] == stored_mapping["label_to_intent"]
