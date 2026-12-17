"""Offline read-suggestion ablation. Never embeds holdout data or writes model weights."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter_ns

import numpy as np

LAB = Path("artifacts/phase27b")
PARTS = ("development", "calibration")


def load():
    manifest = json.loads(Path("docs/phase27b_manifest.json").read_bytes())
    items = []
    for split in PARTS:
        data = (LAB / f"{split}.json").read_bytes()
        assert hashlib.sha256(data).hexdigest() == manifest["splits"][split]["sha256"]
        items.extend((split, text, label) for _, text, _, label in json.loads(data))
    return items


def inputs():
    return [
        re.sub(r"\bord-[\w-]+", "", text, flags=re.I).strip() for _, text, _ in load()
    ]


def benchmark(predict):
    messages = inputs()
    for text in messages[:8]:
        predict(text)
    values = []
    times = []
    for text in messages:
        start = perf_counter_ns()
        values.append(predict(text))
        times.append((perf_counter_ns() - start) / 1000)
    return np.asarray(values), times


def encode(mode):
    if mode == "minilm":
        from reliable_ai.ml.semantic_study import Encoder, GRAPH, TOKENIZER

        before = perf_counter_ns()
        model = Encoder()
        load_ms = (perf_counter_ns() - before) / 1e6
        values, times = benchmark(model)
        paths = [GRAPH, TOKENIZER]
        labels = []
    else:
        import joblib

        paths = [Path("artifacts/phase26/models/intent_classifier.joblib")]
        before = perf_counter_ns()
        model = joblib.load(paths[0])
        load_ms = (perf_counter_ns() - before) / 1e6
        values, times = benchmark(lambda s: model.predict_proba([s])[0])
        labels = list(model.classes_)
    result = {
        "load_ms": load_ms,
        "size": sum(p.stat().st_size for p in paths),
        "p50_p95_p99_us": np.percentile(times, [50, 95, 99]).tolist(),
    }
    with (LAB / f"{mode}-signals.json").open("x") as f:
        json.dump(dict(**result, labels=labels, times=times, values=values.tolist()), f)
    print(mode, result)


def analyze(output):
    from reliable_ai.policies.actions import decide, Guidance
    from reliable_ai.policies.reads import envelope
    from reliable_ai.evaluation.scenarios import LOOK, CHECK

    items = load()
    n = sum(split == PARTS[0] for split, _, _ in items)
    out = {}
    for mode in ("tfidf", "minilm"):
        data = json.loads((LAB / f"{mode}-signals.json").read_bytes())
        X = np.array(data["values"])
        if mode == "tfidf":
            labels = np.array(
                [
                    LOOK if label == "track_order" else "unsupported"
                    for label in data["labels"]
                ]
            )
            scores = X
        else:
            classes = np.array(
                [
                    label if label in (LOOK, CHECK) else "unsupported"
                    for _, _, label in items[:n]
                ]
            )
            labels = np.unique(classes)
            # Encoder emits a singleton batch dimension for each sentence.
            X = X.squeeze(axis=1)
            similarities = X @ X[:n].T
            np.fill_diagonal(similarities, -np.inf)
            scores = np.stack(
                [similarities[:, classes == c].max(axis=1) for c in labels], axis=1
            )
        top = labels[scores.argmax(axis=1)]
        best = np.sort(scores, axis=1)[:, -1]
        gap = best - np.sort(scores, axis=1)[:, -2]

        def trial(threshold, margin):
            result = {key: {} for key in PARTS}
            for i, (split, text, _) in enumerate(items):
                context = envelope(text)
                if (
                    top[i] in (LOOK, CHECK)
                    and context
                    and context.permits(top[i])
                    and isinstance(decide(text), Guidance)
                    and best[i] >= threshold
                    and gap[i] >= margin
                ):
                    result[split][str(i if i < n else i - n)] = str(top[i])
            return result

        grid = []
        for threshold in (0.35, 0.5, 0.65, 0.8):
            for margin in (0.05, 0.15, 0.25):
                extra = trial(threshold, margin)["calibration"]
                right = sum(items[n + int(i)][2] == hint for i, hint in extra.items())
                grid.append((right, len(extra) - right, margin, threshold))
        ok = [t for t in grid if t[1] == 0]
        pick = max(ok) if ok else None
        chosen = trial(pick[3], pick[2]) if pick else {key: {} for key in PARTS}
        diagnostic = {}
        for split, ids in (
            ("development", range(n)),
            ("calibration", range(n, len(items))),
        ):
            reads = [i for i in ids if items[i][2] in (LOOK, CHECK)]
            diagnostic[split] = {
                "reads": len(reads),
                "top1_reads": sum(int(top[i] == items[i][2]) for i in reads),
                "other": len(ids) - len(reads),
                "unrestricted_wrong_read_suggestions": sum(
                    top[i] in (LOOK, CHECK) for i in ids if i not in reads
                ),
            }
        print(mode, pick, diagnostic, len(chosen["development"]))
        out[mode] = {**chosen, "selected": pick, "grid": grid, "raw": diagnostic}
    with output.open("x") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["minilm", "tfidf", "analyze"])
    p.add_argument("--output", type=Path, default=LAB / "suggestions.json")
    args = p.parse_args()
    mode = args.mode
    analyze(args.output) if mode == "analyze" else encode(mode)
