"""Evaluate the saved pipeline on the untouched test split. No fitting or tuning."""

import csv
import json
from collections import Counter

import joblib
import numpy as np

from reliable_ai.ml.dataset import PROJECT_ROOT


def main():
    model = joblib.load(PROJECT_ROOT / "models/intent_classifier.joblib")
    with (PROJECT_ROOT / "data/processed/test.csv").open(encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    x = [row["instruction"] for row in rows]
    y = np.array([row["intent"] for row in rows])
    probs = model.predict_proba(x)
    conf = probs.max(axis=1)
    correct = model.classes_[probs.argmax(axis=1)] == y
    bins = np.minimum((conf * 10).astype(int), 9)
    ece = sum(
        float(mask.mean() * abs(conf[mask].mean() - correct[mask].mean()))
        for i in np.unique(bins)
        if (mask := bins == i).any()
    )
    query = "Where is my order?"
    vectorizer = model.steps[0][1]
    q = model.predict_proba([query])[0]
    summary = {
        "n": len(x),
        "accuracy": float(correct.mean()),
        "confidence": float(conf.mean()),
        "ece_10": ece,
        "top_label_brier": float(np.mean((conf - correct) ** 2)),
        "query_features": vectorizer.get_feature_names_out()[
            vectorizer.transform([query]).indices
        ].tolist(),
        "query_top3": {model.classes_[i]: float(q[i]) for i in q.argsort()[-3:][::-1]},
        "query_bin_classes": len(Counter(y[bins == int(q.max() * 10)])),
    }
    for name, mask in {
        "accepted": conf >= 0.65,
        "fallback": conf < 0.65,
        "query_bin": bins == min(9, int(q.max() * 10)),
    }.items():
        summary[name] = {
            "n": int(mask.sum()),
            "accuracy": float(correct[mask].mean()) if mask.any() else None,
        }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
