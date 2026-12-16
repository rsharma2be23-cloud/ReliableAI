"""One offline Phase 25 transfer study. See docs/TRANSFER_STUDY.md."""

import json
import platform
import subprocess
from importlib.metadata import version
from time import perf_counter

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from reliable_ai.ml.generalization_study import diagnostic
from reliable_ai.ml.robustness import THRESHOLD, summarize
from reliable_ai.ml.transfer_data import BASE, LAB, digest, split, verify_inputs

PROTOCOL = "f72c2e51dd5ae254775c31068e49e694c67e43d35120c3d93c47128533ff141a"
GRAPH = LAB / "model_quint8_avx2.onnx"
TOKENIZER = LAB / "tokenizer.json"


def frozen_data():
    inputs = verify_inputs()
    parts, tests, negatives, audit = split()
    manifest = (LAB / "protocol.json").read_bytes()
    if digest(manifest) != PROTOCOL or json.loads(manifest) != {
        "inputs": inputs,
        **audit,
    }:
        raise ValueError("Protocol or partitions changed")
    return parts, tests, negatives


def pooled(hidden, mask):
    weights = mask[..., None].astype(np.float32)
    return normalize((hidden * weights).sum(axis=1) / weights.sum(axis=1).clip(min=1))


class Encoder:
    """Lazy research-only dependencies. Encode singly to avoid batch-dependent quantization."""

    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.model = ort.InferenceSession(
            str(GRAPH), options, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(str(TOKENIZER))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(max_length=256)

    def __call__(self, text):
        tokens = self.tokenizer.encode(text)
        ids = np.array([tokens.ids], dtype=np.int64)
        mask = np.array([tokens.attention_mask], dtype=np.int64)
        result = self.model.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            },
        )
        return pooled(result[0], mask)


def accepted(y, classes, p, threshold):
    keep = p.max(axis=1) >= threshold
    errors = (classes[p.argmax(axis=1)] != y) & keep
    n = int(keep.sum())
    return {
        "accepted": n,
        "coverage": float(keep.mean()),
        "false_accepts": int(errors.sum()),
        "accepted_accuracy": 1 - float(errors.sum()) / n if n else None,
    }


def cutoff(synthetic, external, classes):
    for t in range(65, 101):
        a = accepted(synthetic[0], classes, synthetic[1], t / 100)
        b = accepted(external[0], classes, external[1], t / 100)
        if (
            a["accepted"]
            and b["accepted"]
            and a["false_accepts"] * 200 <= a["accepted"]
            and not b["false_accepts"]
        ):
            return t / 100
    return 1.01  # explicit reject-all sentinel


def delta(correct, reference):
    diff = np.asarray(correct, dtype=int) - np.asarray(reference, dtype=int)
    samples = np.random.default_rng(42).choice(diff, (10000, len(diff))).mean(axis=1)
    return {
        "delta_pp": 100 * float(diff.mean()),
        "ci95_pp": np.percentile(samples * 100, [2.5, 97.5]).tolist(),
        "gains": int((diff > 0).sum()),
        "losses": int((diff < 0).sum()),
    }


def gate(results, policy, paired):
    base = results["serving"]
    failures = []
    if results[policy["head"]]["external"]["macro_f1"] <= base["external"]["macro_f1"]:
        failures.append("external macro F1")
    if paired["ci95_pp"][0] <= 0:
        failures.append("external interval")
    for key, tolerance in (("synthetic", 0.005), ("shift_v2", 0), ("frozen_v3", 0)):
        if results[policy["head"]][key]["accuracy"] < base[key]["accuracy"] - tolerance:
            failures.append(key + " accuracy")
    for key, row in policy["scores"].items():
        if "rejected" in row:
            if row["rejected"] < base[key]["rejected"]:
                failures.append(key + " rejection")
        else:
            if row["false_accepts"] > base[key]["false_accepts"]:
                failures.append(key + " false accepts")
            if row["accepted"] < base[key]["accepted"]:
                failures.append(key + " coverage")
    return failures


def score(y, classes, p):
    result = diagnostic(y, classes, p)
    target = np.asarray(y)[:, None] == classes
    result["multiclass_brier"] = float(np.mean(((p - target) ** 2).sum(axis=1)))
    return result


def reject(p, t):
    return {"n": len(p), "rejected": int((p.max(axis=1) < t).sum())}


def save(path, data):
    payload = json.dumps(data, indent=2, allow_nan=False)
    with path.open("x", encoding="utf-8") as f:
        f.write(payload)


def latency(predict, probes):
    times = []
    for text, _ in probes * 11:
        start = perf_counter()
        predict(text)
        times.append((perf_counter() - start) * 1000)
    values = times[len(probes) :]
    return {
        "p50_p95_p99_ms": np.percentile(values, [50, 95, 99]).tolist(),
        "samples_ms": values,
    }


def run():
    import psutil

    parts, tests, negatives = frozen_data()
    out = LAB / "run-v1"
    out.mkdir()
    meta = {
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "protocol": PROTOCOL,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "processor": platform.processor(),
        "versions": {
            k: version(k)
            for k in (
                "onnxruntime",
                "tokenizers",
                "numpy",
                "scipy",
                "scikit-learn",
                "joblib",
                "psutil",
            )
        },
    }
    serving = joblib.load(BASE)  # Local SHA-256 checked before loading.
    classes = serving.classes_
    encoder = Encoder()
    times = {}

    def embed(name, rows):
        start = perf_counter()
        features = np.vstack([encoder(text) for text, _ in rows])
        times[name] = perf_counter() - start
        return features

    features = {name: embed(name, rows) for name, rows in parts.items()}
    labels = {k: np.array([y for _, y in rows]) for k, rows in parts.items()}
    heads, development, resources = {}, {}, {"serving": {"bytes": BASE.stat().st_size}}
    for name, keys in (("semantic", ["train"]), ("adapted", ["train", "extra"])):
        x = np.vstack([features[k] for k in keys])
        y = np.concatenate([labels[k] for k in keys])
        start = perf_counter()
        head = LogisticRegression(C=10, max_iter=1000, random_state=42).fit(x, y)
        seconds = perf_counter() - start
        if not np.array_equal(head.classes_, classes) or head.n_iter_.max() >= 1000:
            raise ValueError("Invalid class order or nonconvergence")
        heads[name] = head
        path = out / f"{name}.npz"
        np.savez(
            path,
            coef=head.coef_,
            intercept=head.intercept_,
            labels=np.array(classes, dtype=str),
        )
        resources[name] = {
            "fit_s": seconds,
            "train_encode_s": sum(times[k] for k in keys),
            "bytes": GRAPH.stat().st_size
            + TOKENIZER.stat().st_size
            + path.stat().st_size,
            "head_sha256": digest(path.read_bytes()),
        }
        development[name] = {
            k: summarize(labels[k], classes, head.predict_proba(features[k]))[
                "macro_f1"
            ]
            for k in ("dev", "ext_dev")
        }
    winner = max(heads, key=lambda k: sum(development[k].values()))
    calibration = {
        k: (labels[k], heads[winner].predict_proba(features[k]))
        for k in ("cal", "ext_cal")
    }
    t = cutoff(calibration["cal"], calibration["ext_cal"], classes)
    policy = {
        "head": winner,
        "threshold": t,
        "scores": {},
        "calibration": {
            k: accepted(y, classes, p, t) for k, (y, p) in calibration.items()
        },
    }
    save(
        out / "selection.json",
        {
            "meta": meta,
            "development": development,
            "policy": policy,
            "resources": resources,
        },
    )
    print(f"Locked {winner} at {t} before scoring", flush=True)

    results = {k: {} for k in ("serving", *heads)}
    paired = {}
    for key, rows in (tests | negatives).items():
        x, y = zip(*rows)
        dense = embed(key, rows)
        probs = {"serving": serving.predict_proba(x)} | {
            k: h.predict_proba(dense) for k, h in heads.items()
        }
        np.savez(
            out / f"{key}.npz",
            **probs,
            classes=np.array(classes, dtype=str),
            truth=np.array(y, dtype=str),
        )
        for model, p in probs.items():
            results[model][key] = (
                score(y, classes, p) if key in tests else reject(p, THRESHOLD)
            )
        p = probs[winner]
        policy["scores"][key] = (
            accepted(y, classes, p, t) if key in tests else reject(p, t)
        )
        if key == "external":
            hits = {k: classes[p.argmax(axis=1)] == y for k, p in probs.items()}
            paired = {k: delta(hits[k], hits["serving"]) for k in heads}
            paired["data_effect"] = delta(hits["adapted"], hits["semantic"])

    failures = gate(results, policy, paired[winner])
    timings = {
        "serving": latency(
            lambda text: serving.predict_proba([text]), tests["frozen_v3"]
        )
    }
    for name, head in heads.items():
        timings[name] = latency(
            lambda text, h=head: h.predict_proba(encoder(text)), tests["frozen_v3"]
        )
    memory = psutil.Process().memory_info()
    report = {
        "meta": meta,
        "resources": resources,
        "development": development,
        "encode_s": times,
        "policy": policy,
        "results": results,
        "paired": paired,
        "failures": failures,
        "study_rss_bytes": memory.rss,
        "study_peak_ws_bytes": getattr(memory, "peak_wset", None),
        "timings": timings,
    }
    save(out / "results.json", report)
    save(
        out / "checksums.json",
        {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir())},
    )
    print("Advancement failures", failures)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        run()
