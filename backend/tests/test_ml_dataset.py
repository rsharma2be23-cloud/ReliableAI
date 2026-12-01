import csv
import json

import pytest

from reliable_ai.ml.dataset import (
    clean_rows,
    make_label_mappings,
    make_stratified_splits,
    prepare_csv,
    read_csv_rows,
)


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


def write_csv(path, rows, fieldnames=("instruction", "intent", "response")):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def test_read_csv_requires_instruction_and_intent(tmp_path):
    source = tmp_path / "missing-intent.csv"
    write_csv(source, [{"instruction": "hello", "response": "ignored"}], ("instruction", "response"))

    with pytest.raises(ValueError, match="intent"):
        read_csv_rows(source)


def test_clean_rows_removes_invalid_values_and_normalized_duplicates():
    rows = [
        {"instruction": "  I need\thelp   now! ", "intent": "account_help"},
        {"instruction": "i need help now!", "intent": "account_help"},
        {"instruction": " I NEED HELP NOW! ", "intent": "other_intent"},
        {"instruction": " \t ", "intent": "empty_text"},
        {"instruction": "no label", "intent": "  "},
        {"instruction": None, "intent": "account_help"},
    ]

    cleaned, report = clean_rows(rows)

    assert cleaned == [{"instruction": "I need help now!", "intent": "account_help"}]
    assert report == {
        "original_rows": 6,
        "invalid_rows_removed": 3,
        "duplicate_rows_removed": 2,
        "conflicting_duplicate_rows": 1,
        "removed_rows": 5,
        "final_rows": 1,
        "intent_classes": 1,
    }


def test_label_mapping_is_stable_and_reversible():
    forward_a, reverse_a = make_label_mappings(["refund", "account", "refund", "delivery"])
    forward_b, reverse_b = make_label_mappings(["delivery", "refund", "account"])

    assert forward_a == forward_b == {"account": 0, "delivery": 1, "refund": 2}
    assert reverse_a == reverse_b == {"0": "account", "1": "delivery", "2": "refund"}


def test_stratified_splits_are_reproducible_and_do_not_leak_duplicates():
    rows = sample_rows()
    duplicate = {
        "instruction": f"  {rows[0]['instruction'].upper()}  ",
        "intent": rows[0]["intent"],
    }
    rows.append(duplicate)
    rows, cleanup_report = clean_rows(rows)
    assert cleanup_report["duplicate_rows_removed"] == 1
    left = make_stratified_splits(rows, seed=17)
    right = make_stratified_splits(rows, seed=17)

    assert left == right
    assert sum(map(len, left.values())) == len(rows)
    split_keys = {
        name: {row["instruction"].casefold() for row in split}
        for name, split in left.items()
    }
    assert not (split_keys["train"] & split_keys["validation"])
    assert not (split_keys["train"] & split_keys["test"])
    assert not (split_keys["validation"] & split_keys["test"])
    for split in left.values():
        assert {row["intent"] for row in split} == {
            "billing_help", "delivery_status", "refund_request", "update_account"
        }


def test_prepare_csv_saves_split_sizes_and_both_mappings(tmp_path):
    source = tmp_path / "source.csv"
    write_csv(source, sample_rows())
    output = tmp_path / "processed"

    report = prepare_csv(source, output, seed=29)

    assert report["original_rows"] == 48
    assert report["removed_rows"] == 0
    assert report["final_rows"] == 48
    assert report["intent_classes"] == 4
    assert sum(report["split_sizes"].values()) == 48
    mappings = json.loads((output / "label_mapping.json").read_text(encoding="utf-8"))
    assert mappings["intent_to_label"]["billing_help"] == 0
    assert mappings["label_to_intent"]["0"] == "billing_help"
    assert (output / "train.csv").is_file()
    assert (output / "validation.csv").is_file()
    assert (output / "test.csv").is_file()
    with (output / "train.csv").open(encoding="utf-8", newline="") as prepared:
        assert next(csv.reader(prepared)) == ["instruction", "intent", "label"]


def test_stratification_rejects_classes_with_too_few_rows():
    rows = [
        {"instruction": "first example", "intent": "one"},
        {"instruction": "second example", "intent": "one"},
        {"instruction": "third example", "intent": "two"},
    ]
    with pytest.raises(ValueError, match="at least 3 rows per intent"):
        make_stratified_splits(rows)
