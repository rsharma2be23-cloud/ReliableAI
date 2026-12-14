"""Offline model comparison. Never writes to the serving artifact directory."""

import argparse
import io
import json
import re
from pathlib import Path
from time import perf_counter_ns

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, f1_score, log_loss
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC
from sklearn.utils.extmath import softmax

from reliable_ai.ml.dataset import PROJECT_ROOT, SPLIT_NAMES, read_csv_rows
from reliable_ai.ml.field_v1 import CASES
from reliable_ai.ml.shift_cases import SHIFT_V2, UNRELATED_V2
from reliable_ai.ml.train import make_pipeline

THRESHOLD = 0.65
SEED = 42


def canonical(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def overlaps(texts, reserved):
    """Exact canonical match or >= .88 cosine on binary character 4-grams."""
    keys = [canonical(text) for text in texts]
    holdout = [canonical(text) for text in reserved]
    blocked = set(holdout)
    vectorizer = TfidfVectorizer(
        analyzer="char",
        ngram_range=(4, 4),
        binary=True,
        use_idf=False,
        dtype=np.float32,
    )
    matrix = vectorizer.fit_transform(keys + holdout)
    reference = matrix[len(keys) :].T.tocsr()
    matches = []
    for start in range(0, len(keys), 128):
        chunk = matrix[start : min(start + 128, len(keys))]
        similarities = (chunk @ reference).max(axis=1).toarray().ravel()
        matches.extend(
            value >= 0.88 or key in blocked
            for value, key in zip(similarities, keys[start : start + 128])
        )
    return matches


def exclude(rows, reserved):
    mask = overlaps([x for x, _ in rows], [x for x, _ in reserved])
    return [row for match, row in zip(mask, rows) if not match]


def partitions(directory):
    raw = {
        split: [
            (row["instruction"], row["intent"])
            for row in read_csv_rows(directory / f"{split}.csv")
        ]
        for split in SPLIT_NAMES
    }
    field = [(text, label) for _, label, text in CASES if label]
    shift = [(text, label) for label, texts in SHIFT_V2.items() for text in texts]
    reject = [(text, None) for _, label, text in CASES if not label] + [
        (text, None) for text in UNRELATED_V2
    ]
    tests = {"synthetic": raw["test"], "field_v1": field, "shift_v2": shift}
    manual = field + shift + reject
    if len({canonical(x) for x, _ in manual}) != len(manual):
        raise ValueError("Repeated manual evaluation case")
    held = raw["test"] + manual
    legacy = raw["train"] + raw["validation"]
    audit = {
        "legacy_manual_matches": sum(
            overlaps([x for x, _ in manual], [x for x, _ in legacy])
        )
    }
    if audit["legacy_manual_matches"]:
        raise ValueError("Independent examples overlap historical training")
    development, calibration = train_test_split(
        raw["validation"],
        test_size=0.5,
        random_state=SEED,
        stratify=[y for _, y in raw["validation"]],
    )
    calibration = exclude(calibration, held)
    development = exclude(development, held + calibration)
    training = exclude(raw["train"], held + calibration + development)
    audit.update(
        train=len(training),
        development=len(development),
        calibration=len(calibration),
        original_train=len(raw["train"]),
        original_validation=len(raw["validation"]),
    )
    if any(
        {y for _, y in split} != set(SHIFT_V2)
        for split in (training, development, calibration, raw["test"])
    ):
        raise ValueError("Intent mapping mismatch or missing class")
    return training, development, calibration, tests, reject, audit


def hybrid():
    # Sparse subword evidence can survive local misspellings without a vocabulary download.
    features = FeatureUnion(
        [
            (
                "words",
                TfidfVectorizer(
                    ngram_range=(1, 2), max_features=50000, sublinear_tf=True
                ),
            ),
            (
                "chars",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=2,
                    max_features=30000,
                    sublinear_tf=True,
                ),
            ),
        ]
    )
    return Pipeline(
        [
            ("features", features),
            ("classifier", LinearSVC(random_state=SEED, dual="auto")),
        ]
    )


def select(training, development, calibration):
    x, y = zip(*training)
    dx, dy = zip(*development)
    cx, cy = zip(*calibration)
    candidates = {"word_logistic": make_pipeline(), "word_char_svm": hybrid()}
    scores = {}
    for name, model in candidates.items():
        model.fit(x, y)
        scores[name] = float(f1_score(dy, model.predict(dx), average="macro"))
    # Predeclare a development-only choice, no test-dependent parameters.
    name = max(scores, key=scores.get)
    selected = candidates[name]
    logits = selected.decision_function(cx)
    temperature = min(
        np.geomspace(0.03, 3, 81),
        key=lambda t: log_loss(cy, softmax(logits / t), labels=selected.classes_),
    )
    return candidates, name, scores, float(temperature)


def proba(model, texts, temperature):
    if temperature is None:
        return model.predict_proba(texts)
    return softmax(model.decision_function(texts) / temperature)


def summarize(labels, classes, probabilities):
    labels = np.asarray(labels)
    predicted = np.asarray(classes)[probabilities.argmax(axis=1)]
    confidence = probabilities.max(axis=1)
    accepted = confidence >= THRESHOLD
    correct = labels == predicted
    bins = np.minimum(9, (confidence * 10).astype(int))
    ece = sum(
        (bins == i).mean()
        * abs(correct[bins == i].mean() - confidence[bins == i].mean())
        for i in np.unique(bins)
    )
    names = np.unique(labels)
    report = classification_report(
        labels, predicted, labels=names, output_dict=True, zero_division=0
    )
    return {
        "n": len(labels),
        "correct": int(correct.sum()),
        "accuracy": float(correct.mean()),
        "macro_f1": report["macro avg"]["f1-score"],
        "weighted_f1": report["weighted avg"]["f1-score"],
        "per_class": {label: report[label] for label in names},
        "ece10": float(ece),
        "mean_confidence": float(confidence.mean()),
        "accepted": int(accepted.sum()),
        "fallback": int((~accepted).sum()),
        "coverage": float(accepted.mean()),
        "accepted_accuracy": float(correct[accepted].mean())
        if accepted.any()
        else None,
    }


def evaluate(model, temperature, tests, reject):
    results = {}
    for name, rows in tests.items():
        x, y = zip(*rows)
        results[name] = summarize(y, model.classes_, proba(model, x, temperature))
    scores = proba(model, [x for x, _ in reject], temperature).max(axis=1)
    for name, part in [("ambiguous", scores[:4]), ("unrelated", scores[4:])]:
        results[name] = {"rejected": int((part < THRESHOLD).sum()), "n": len(part)}
    stream = io.BytesIO()
    joblib.dump((model, temperature), stream)
    results["bytes"] = stream.tell()
    sample = tests["shift_v2"]
    durations = []
    for text, _ in sample * 6:
        start = perf_counter_ns()
        proba(model, [text], temperature)
        durations.append((perf_counter_ns() - start) / 1e6)
    results["latency_ms"] = dict(
        zip(
            ["p50", "p95", "p99"],
            np.percentile(durations[len(sample) :], [50, 95, 99]).tolist(),
        )
    )
    return results


def run():
    training, development, calibration, tests, reject, audit = partitions(
        PROJECT_ROOT / "data" / "processed"
    )
    print("Split audit", audit, flush=True)
    candidates, name, scores, temperature = select(training, development, calibration)
    original = joblib.load(PROJECT_ROOT / "models" / "intent_classifier.joblib")
    models = {
        "legacy": (original, None),
        "clean_word": (candidates["word_logistic"], None),
        "selected": (candidates[name], temperature),
    }
    return {
        "seed": SEED,
        "threshold": THRESHOLD,
        "split_audit": audit,
        "development_macro_f1": scores,
        "selected": name,
        "temperature": temperature,
        "results": {
            k: evaluate(model, t, tests, reject) for k, (model, t) in models.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    path = parser.parse_args().output
    if path.exists():
        parser.error("Choose a new report path")
    report = run()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    print("Saved comparison", path)
