"""Compare sparse intent models on frozen, offline diagnostics."""

import argparse
import hashlib
import io
import json
import platform
import subprocess
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, log_loss
from sklearn.pipeline import Pipeline
from sklearn.utils.extmath import softmax
from threadpoolctl import threadpool_limits

from reliable_ai.ml.dataset import PROJECT_ROOT, read_csv_rows
from reliable_ai.ml.robustness import (
    THRESHOLD,
    exclude,
    hybrid,
    overlaps,
    partitions,
    proba,
    summarize,
)
from reliable_ai.ml.study_cases import EXAMPLES, UNRELATED


def has_overlap(rows, held):
    return any(overlaps([text for text, _ in rows], [text for text, _ in held]))


def split():
    directory = PROJECT_ROOT / "data" / "processed"
    train, dev, cal, tests, old_ood, audit = partitions(directory)
    extra, extra_dev, extra_cal, final = [
        [(rows[index], label) for label, rows in EXAMPLES.items()] for index in range(4)
    ]
    unrelated = [(text, None) for text in UNRELATED]
    old_held = sum(tests.values(), []) + old_ood
    frozen = final + unrelated
    if set(EXAMPLES) != {label for _, label in train}:
        raise ValueError("Probe labels do not match training")
    original_fit = [
        (row["instruction"], row["intent"])
        for name in ("train", "validation")
        for row in read_csv_rows(directory / f"{name}.csv")
    ]
    if has_overlap(frozen, original_fit + old_held):
        raise ValueError("Frozen cases overlap historical data")
    held = old_held + frozen
    cal = exclude(cal + extra_cal, held)
    dev = exclude(dev + extra_dev, held + cal)
    clean = exclude(train, held + cal + dev)
    augmentation = exclude(extra, held + cal + dev + clean)
    return (
        clean,
        augmentation,
        dev,
        cal,
        tests | {"frozen_v3": final},
        {"prior_unrelated": old_ood[4:], "frozen_unrelated": unrelated},
        audit,
    )


def diagnostic(labels, classes, probabilities):
    result = summarize(labels, classes, probabilities)
    index = probabilities.argmax(axis=1)
    correct = classes[index] == np.asarray(labels)
    score = probabilities.max(axis=1)
    bins = np.minimum(9, (score * 10).astype(int))
    result.update(
        macro_precision=float(
            np.mean([v["precision"] for v in result["per_class"].values()])
        ),
        macro_recall=float(
            np.mean([v["recall"] for v in result["per_class"].values()])
        ),
        labels=classes.tolist(),
        confusion_matrix=confusion_matrix(
            labels, classes[index], labels=classes
        ).tolist(),
        top_label_brier=float(np.mean((score - correct) ** 2)),
        false_accepts=int(((score >= THRESHOLD) & ~correct).sum()),
        false_accept_rate=float(np.mean((score >= THRESHOLD) & ~correct)),
        calibration=[
            {
                "n": int((bins == i).sum()),
                "confidence": float(score[bins == i].mean()),
                "accuracy": float(correct[bins == i].mean()),
            }
            for i in np.unique(bins)
        ],
        risk_coverage=[
            {
                "threshold": float(t),
                "coverage": float(keep.mean()),
                "risk": float((~correct[keep]).mean()) if keep.any() else None,
            }
            for t in np.linspace(0, 1, 101)
            for keep in [score >= t]
        ],
    )
    return result


def fitted(rows):
    model = Pipeline(
        [
            ("features", hybrid().named_steps["features"]),
            ("classifier", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )
    start = perf_counter()
    model.fit(*zip(*rows))
    return model, perf_counter() - start


def score_model(model, temperature, tests, negatives, training_seconds):
    results = {}
    raw = {}
    for name, rows in tests.items():
        x, y = zip(*rows)
        p = proba(model, x, temperature)
        results[name] = diagnostic(y, model.classes_, p)
        raw[name] = {
            "true": y,
            "confidence": p.max(axis=1).tolist(),
            "predicted": model.classes_[p.argmax(axis=1)].tolist(),
        }
    for name, rows in negatives.items():
        p = proba(model, [text for text, _ in rows], temperature)
        confidence = p.max(axis=1)
        results[name] = {
            "n": len(rows),
            "rejected": int((confidence < THRESHOLD).sum()),
            "false_accept_rate": float((confidence >= THRESHOLD).mean()),
        }
        raw[name] = confidence.tolist()
    buf = io.BytesIO()
    joblib.dump((model, temperature), buf)
    durations = []
    for text, _ in tests["frozen_v3"] * 11:
        start = perf_counter()
        proba(model, [text], temperature)
        durations.append((perf_counter() - start) * 1000)
    durations = durations[len(tests["frozen_v3"]) :]
    results.update(
        training_seconds=training_seconds,
        model_bytes=buf.tell(),
        latency_ms=dict(
            zip(("p50", "p95", "p99"), np.percentile(durations, [50, 95, 99]).tolist())
        ),
    )
    return results, raw, durations


def run():
    clean, extra, dev, cal, tests, negatives, audit = split()
    artifact = PROJECT_ROOT / "models" / "intent_classifier.joblib"
    base = joblib.load(artifact)
    sparse, seconds = fitted(clean)
    augmented, aug_seconds = fitted(clean + extra)
    x, y = zip(*cal)
    logits = augmented.decision_function(x)
    start = perf_counter()
    temperature = float(
        min(
            np.geomspace(0.2, 3, 81),
            key=lambda t: log_loss(y, softmax(logits / t), labels=augmented.classes_),
        )
    )
    cal_seconds = perf_counter() - start
    candidates = {
        "serving": (base, None, None),
        "word_char": (sparse, None, seconds),
        "word_char_augmented": (augmented, None, aug_seconds),
        "word_char_calibrated": (augmented, temperature, aug_seconds + cal_seconds),
    }
    development = {}
    for name, (model, temp, _) in candidates.items():
        x, y = zip(*dev)
        development[name] = diagnostic(y, model.classes_, proba(model, x, temp))
    results, predictions, latencies = {}, {}, {}
    for name, (model, temp, fit_time) in candidates.items():
        results[name], predictions[name], latencies[name] = score_model(
            model, temp, tests, negatives, fit_time
        )
    return {
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "model_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "data_hashes": {
            name: hashlib.sha256(
                (PROJECT_ROOT / "data" / "processed" / name).read_bytes()
            ).hexdigest()
            for name in ("train.csv", "validation.csv", "test.csv")
        },
        "platform": platform.platform(),
        "sklearn": sklearn.__version__,
        "threads": 1,
        "threshold": THRESHOLD,
        "temperature": temperature,
        "seed": 42,
        "counts": audit
        | {
            "study_train": len(clean),
            "augmentation": len(extra),
            "study_dev": len(dev),
            "study_cal": len(cal),
        },
        "results": results,
        "development": development,
        "predictions": predictions,
        "latency_samples_ms": latencies,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with threadpool_limits(limits=1), args.output.open("x", encoding="utf-8") as output:
        json.dump(run(), output, indent=2, allow_nan=False)
