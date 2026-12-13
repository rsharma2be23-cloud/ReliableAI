"""Score independent v1 examples only after checking all reference splits."""

import json
import joblib
import numpy as np
from sklearn.metrics import f1_score
from reliable_ai.ml.dataset import (
    PROJECT_ROOT,
    SPLIT_NAMES,
    read_csv_rows,
    duplicate_key,
)
from reliable_ai.ml.field_v1 import CASES


def evaluate(model, reference):
    keys = [duplicate_key(text) for _, _, text in CASES]
    if len(keys) != len(set(keys)) or set(keys).intersection(reference):
        raise ValueError("Duplicate or overlapping evaluation example")
    probs = model.predict_proba([text for _, _, text in CASES])
    pred = model.classes_[probs.argmax(axis=1)]
    confidence = probs.max(axis=1)
    truth = np.array([label or "" for _, label, _ in CASES])
    valid = truth != ""
    correct = pred[valid] == truth[valid]
    scores = confidence[valid]
    bins = np.minimum((scores * 10).astype(int), 9)
    ece = sum(
        (bins == i).mean() * abs(correct[bins == i].mean() - scores[bins == i].mean())
        for i in np.unique(bins)
    )
    return {
        "version": "field-v1",
        "examples": len(keys),
        "labeled": int(valid.sum()),
        "accuracy": float(correct.mean()),
        "macro_f1": float(
            f1_score(
                truth[valid],
                pred[valid],
                labels=np.unique(truth[valid]),
                average="macro",
                zero_division=0,
            )
        ),
        "mean_confidence": float(scores.mean()),
        "ece10": float(ece),
        "fallback_labeled": int((scores < 0.65).sum()),
        "fallback_unlabeled": int((confidence[~valid] < 0.65).sum()),
        "groups": {
            group: {
                "n": len(indices),
                "fallback": int((confidence[indices] < 0.65).sum()),
                "correct": int((pred[indices] == truth[indices]).sum())
                if valid[indices].all()
                else None,
            }
            for group in sorted({row[0] for row in CASES})
            if (indices := [i for i, row in enumerate(CASES) if row[0] == group])
        },
    }


if __name__ == "__main__":
    reference = {
        duplicate_key(row["instruction"])
        for split in SPLIT_NAMES
        for row in read_csv_rows(PROJECT_ROOT / "data" / "processed" / f"{split}.csv")
    }
    print(
        json.dumps(
            evaluate(
                joblib.load(PROJECT_ROOT / "models" / "intent_classifier.joblib"),
                reference,
            ),
            indent=2,
        )
    )
