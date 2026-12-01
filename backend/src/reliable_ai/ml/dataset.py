"""CSV validation, conservative text normalization, and deterministic splits."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Iterable, Mapping

from sklearn.model_selection import train_test_split

REQUIRED_COLUMNS = ("instruction", "intent")
SPLIT_NAMES = ("train", "validation", "test")
PROJECT_ROOT = Path(__file__).resolve().parents[4]


def normalize_instruction(value: str) -> str:
    """Collapse whitespace while preserving case, words, and punctuation."""
    return " ".join(value.split())


def duplicate_key(instruction: str) -> str:
    """Treat case-only and whitespace-only variants as the same instruction."""
    return normalize_instruction(instruction).casefold()


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read only the required text and label columns from a CSV file."""
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError("CSV is missing a header row")
        missing = [column for column in REQUIRED_COLUMNS if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
        return [
            {column: row.get(column) for column in REQUIRED_COLUMNS}
            for row in reader
        ]


def clean_rows(
    rows: Iterable[Mapping[str, object]],
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Drop invalid rows and keep the first normalized instruction occurrence."""
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    original_rows = 0
    invalid_rows = 0
    duplicate_rows = 0
    conflicting_duplicate_rows = 0
    label_by_key: dict[str, str] = {}

    for row in rows:
        original_rows += 1
        if not isinstance(row, Mapping):
            invalid_rows += 1
            continue
        raw_instruction = row.get("instruction")
        raw_intent = row.get("intent")
        if not isinstance(raw_instruction, str) or not isinstance(raw_intent, str):
            invalid_rows += 1
            continue

        instruction = normalize_instruction(raw_instruction)
        intent = raw_intent.strip()
        if not instruction or not intent:
            invalid_rows += 1
            continue

        key = duplicate_key(instruction)
        if key in seen:
            duplicate_rows += 1
            if label_by_key[key] != intent:
                conflicting_duplicate_rows += 1
            continue

        seen.add(key)
        label_by_key[key] = intent
        cleaned.append({"instruction": instruction, "intent": intent})

    report = {
        "original_rows": original_rows,
        "invalid_rows_removed": invalid_rows,
        "duplicate_rows_removed": duplicate_rows,
        "conflicting_duplicate_rows": conflicting_duplicate_rows,
        "removed_rows": invalid_rows + duplicate_rows,
        "final_rows": len(cleaned),
        "intent_classes": len({row["intent"] for row in cleaned}),
    }
    return cleaned, report


def make_label_mappings(intents: Iterable[str]) -> tuple[dict[str, int], dict[str, str]]:
    """Build mappings whose integer labels do not depend on input row order."""
    ordered_intents = sorted(set(intents))
    intent_to_label = {intent: label for label, intent in enumerate(ordered_intents)}
    label_to_intent = {str(label): intent for intent, label in intent_to_label.items()}
    return intent_to_label, label_to_intent


def make_stratified_splits(
    records: list[dict[str, str]],
    *,
    seed: int = 42,
    train_ratio: float = 0.70,
    validation_ratio: float = 0.15,
    test_ratio: float = 0.15,
) -> dict[str, list[dict[str, str]]]:
    """Create reproducible stratified splits and assert no text leakage."""
    ratios = (train_ratio, validation_ratio, test_ratio)
    if any(ratio <= 0 or ratio >= 1 for ratio in ratios):
        raise ValueError("Each split ratio must be between 0 and 1")
    if abs(sum(ratios) - 1.0) > 1e-9:
        raise ValueError("Train, validation, and test ratios must sum to 1")
    if not records:
        raise ValueError("Cannot split an empty dataset")

    labels = [row["intent"] for row in records]
    counts = Counter(labels)
    if len(counts) < 2 or min(counts.values()) < 3:
        raise ValueError("Stratified train/validation/test splits need at least 3 rows per intent")

    indices = list(range(len(records)))
    train_indices, holdout_indices = train_test_split(
        indices,
        test_size=validation_ratio + test_ratio,
        random_state=seed,
        stratify=labels,
    )
    holdout_labels = [labels[index] for index in holdout_indices]
    validation_fraction = validation_ratio / (validation_ratio + test_ratio)
    validation_indices, test_indices = train_test_split(
        holdout_indices,
        train_size=validation_fraction,
        random_state=seed + 1,
        stratify=holdout_labels,
    )

    splits = {
        "train": [records[index] for index in train_indices],
        "validation": [records[index] for index in validation_indices],
        "test": [records[index] for index in test_indices],
    }

    keys_by_split = {
        name: {duplicate_key(row["instruction"]) for row in split}
        for name, split in splits.items()
    }
    for index, left in enumerate(SPLIT_NAMES):
        for right in SPLIT_NAMES[index + 1 :]:
            if keys_by_split[left] & keys_by_split[right]:
                raise RuntimeError(f"Duplicate instructions leaked between {left} and {right}")
    return splits


def save_prepared_data(
    splits: dict[str, list[dict[str, str]]],
    output_dir: Path,
    report: dict[str, object],
    *,
    seed: int,
) -> dict[str, object]:
    """Write stable CSV splits, class mappings, and a preparation report."""
    output_dir.mkdir(parents=True, exist_ok=True)
    all_intents = [row["intent"] for split in splits.values() for row in split]
    intent_to_label, label_to_intent = make_label_mappings(all_intents)

    for split_name in SPLIT_NAMES:
        target = output_dir / f"{split_name}.csv"
        with target.open("w", encoding="utf-8", newline="") as destination:
            writer = csv.DictWriter(
                destination,
                fieldnames=("instruction", "intent", "label"),
                lineterminator="\n",
            )
            writer.writeheader()
            for row in splits[split_name]:
                writer.writerow(
                    {
                        **row,
                        "label": intent_to_label[row["intent"]],
                    }
                )

    enriched_report: dict[str, object] = {
        **report,
        "seed": seed,
        "split_sizes": {name: len(splits[name]) for name in SPLIT_NAMES},
        "class_counts": dict(sorted(Counter(all_intents).items())),
    }
    with (output_dir / "label_mapping.json").open("w", encoding="utf-8", newline="\n") as out:
        json.dump(
            {"intent_to_label": intent_to_label, "label_to_intent": label_to_intent},
            out,
            indent=2,
            sort_keys=True,
        )
        out.write("\n")
    with (output_dir / "preparation_report.json").open(
        "w", encoding="utf-8", newline="\n"
    ) as out:
        json.dump(enriched_report, out, indent=2, sort_keys=True)
        out.write("\n")
    return enriched_report


def prepare_csv(
    input_path: Path,
    output_dir: Path,
    *,
    seed: int = 42,
) -> dict[str, object]:
    """Read, validate, clean, split, and save one source CSV."""
    rows = read_csv_rows(input_path)
    cleaned, report = clean_rows(rows)
    if not cleaned:
        raise ValueError("No valid instruction/intent rows remain after cleaning")
    splits = make_stratified_splits(cleaned, seed=seed)
    return save_prepared_data(splits, output_dir, report, seed=seed)
