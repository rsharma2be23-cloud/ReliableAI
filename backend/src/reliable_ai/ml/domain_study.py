"""One CPU-only selection and sealed test. No app config or provider calls."""

import io
import json
import subprocess
from time import perf_counter

import joblib
import numpy as np
from scipy.special import softmax
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from reliable_ai.ml.domain_data import ROOT, Row, fingerprint
from reliable_ai.ml.domain_metrics import (
    FAMILIES,
    acceptance,
    advance,
    choose,
    classification,
    compare,
    metrics,
)
from reliable_ai.ml.domain_probes import SUPPORTED
from reliable_ai.ml.semantic_study import GRAPH, TOKENIZER, Encoder, save
from reliable_ai.ml.transfer_data import BASE, LAB, digest, verify_inputs

MANIFEST = "43f807d38610e6bced76370efaee85d1c2b6706fcbf6a810ae8a6db94129ca41"
HEAD_SHA = "c92be9894630e9c90d4972c18a25436cd1cf23c395f465dde07be4a77c662c8b"
HEAD = LAB / "run-v1" / "adapted.npz"
OUT = ROOT / "run-v1"


def read_rows(role):
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf8"))
    if fingerprint(manifest) != MANIFEST:
        raise ValueError("Manifest changed")
    rows = [
        Row(*values)
        for values in json.loads((ROOT / f"{role}.json").read_text(encoding="utf8"))
    ]
    if fingerprint(rows) != manifest[role]["sha256"]:
        raise ValueError("Partition changed")
    return rows


def vectors(encoder, role, rows):
    # Each cache key binds the ordered rows under this versioned study with a pinned encoder.
    name = ROOT / f"{role}-{fingerprint(rows)}.npy"
    checksum = name.with_suffix(".sha256")
    if name.exists():
        if digest(name.read_bytes()) != checksum.read_text():
            raise ValueError("Embedding cache changed")
        matrix = np.load(name, allow_pickle=False)
    else:
        matrix = np.vstack([encoder(r.text) for r in rows])
        with name.open("xb") as stream:
            np.save(stream, matrix, allow_pickle=False)
        with checksum.open("x") as stream:
            stream.write(digest(name.read_bytes()))
    if matrix.shape != (len(rows), 384) or not np.allclose(
        np.linalg.norm(matrix, axis=1), 1, atol=1e-5
    ):
        raise ValueError("Invalid embeddings")
    return matrix


def load_head(path, sha):
    raw = path.read_bytes()
    if digest(raw) != sha:
        raise ValueError("Head checksum mismatch")
    with np.load(io.BytesIO(raw), allow_pickle=False) as a:
        classes, coef, bias = a["labels"], a["coef"], a["intercept"]
    if (
        classes.tolist() != sorted(SUPPORTED)
        or coef.shape != (27, 384)
        or bias.shape != (27,)
        or not np.isfinite(coef).all()
        or not np.isfinite(bias).all()
    ):
        raise ValueError("Incompatible head")
    return classes, coef, bias


class Study:
    def __init__(self):
        verify_inputs()
        self.classes, self.coef, self.bias = load_head(HEAD, HEAD_SHA)
        self.encoder = Encoder()

    def fit(self):
        rows = read_rows("train")
        x = vectors(self.encoder, "train", rows)
        y = np.array([r.label for r in rows])
        supported = np.isin(y, self.classes)
        self.centers = normalize(
            np.stack([x[y == label].mean(axis=0) for label in self.classes])
        )
        self.binary = LogisticRegression(
            C=10, class_weight="balanced", max_iter=1000, random_state=42
        ).fit(x, supported)
        self.words = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2)),
            LogisticRegression(
                C=10, class_weight="balanced", max_iter=1000, random_state=42
            ),
        )
        self.words.fit([r.text for r in rows], supported)

    def probabilities(self, x):
        return softmax(x @ self.coef.T + self.bias, axis=1)

    def domain(self, key, x, texts, p):
        if key == "prototype":
            return (x @ self.centers.T).max(axis=1)
        if key == "margin":
            top = np.partition(p, -2, axis=1)[:, -2:]
            return top[:, 1] - top[:, 0]
        if key == "adapted":
            return p.max(axis=1)
        if key not in ("binary", "hybrid"):
            raise ValueError("Unknown gate")
        support = self.binary.predict_proba(x)[:, 1]
        if key == "binary":
            return support
        return (support + self.words.predict_proba(texts)[:, 1]) / 2

    def select(self, role):
        if role not in ("dev", "cal"):
            raise ValueError("Selection partition required")
        rows = read_rows(role)
        texts = [r.text for r in rows]
        x = vectors(self.encoder, role, rows)
        p = self.probabilities(x)
        kinds = np.array([r.kind for r in rows])
        hit = self.classes[p.argmax(axis=1)] == [r.label for r in rows]
        decisions = {}
        for key in FAMILIES:
            domain = self.domain(key, x, texts, p)
            decision = choose(kinds, hit, p, domain)
            score, _ = metrics(
                rows, self.classes, p, domain, decision["threshold"], 0.68
            )
            score.pop("selective_curve")
            decisions[key] = decision | {"scores": score}
        return decisions

    def single(self, key, text, t):
        if key == "serving":
            p = self.serving.predict_proba([text])
            d = p.max(axis=1)
        else:
            x = self.encoder(text)
            p = self.probabilities(x)
            d = self.domain(key, x, [text], p)
        accept = acceptance(p, d, t, 0.65 if key == "serving" else 0.68)
        return self.classes[p.argmax(axis=1)[0]] if accept[0] else None

    def costs(self, thresholds, rows):
        import psutil

        parts = {}
        for name, obj in (
            ("binary", self.binary),
            ("words", self.words),
            ("prototype", self.centers),
        ):
            path = OUT / f"{name}.joblib"
            joblib.dump(obj, path)
            parts[name] = path.stat().st_size
        base_size = sum(f.stat().st_size for f in (HEAD, GRAPH, TOKENIZER))
        probes = [
            r.text for r in rows if r.source == "simulated" and r.kind == "supported"
        ]
        if len(probes) != 54:
            raise ValueError("Unexpected latency sample")
        times = {}
        resources = {}
        for key, t in thresholds.items():
            for text in probes:
                self.single(key, text, t)
            durations = []
            for text in probes * 5:
                start = perf_counter()
                self.single(key, text, t)
                durations.append(1000 * (perf_counter() - start))
            size = base_size + parts.get(key, 0)
            if key == "hybrid":
                size += parts["words"] + parts["binary"]
            if key == "serving":
                size = BASE.stat().st_size
            resources[key] = {
                "bytes": size,
                "ms": np.percentile(durations, [50, 95, 99]).tolist(),
            }
            times[key] = durations
        save(OUT / "timings.json", times)
        info = psutil.Process().memory_info()
        return resources, {
            "rss": info.rss,
            "peak_working_set": getattr(info, "peak_wset", None),
        }

    def final(self, selection):
        # Read back the saved decisions. No additional fitting in this stage.
        winner = selection["winner"]
        thresholds = {"serving": 0.65, "adapted": 0.68} | {
            k: v["threshold"] for k, v in selection["cal"].items()
        }
        rows = read_rows("test")
        x = vectors(self.encoder, "test", rows)
        texts = [r.text for r in rows]
        self.serving = joblib.load(BASE)
        if not np.array_equal(self.serving.classes_, self.classes):
            raise ValueError("Serving classes changed")
        semantic = self.probabilities(x)
        original = self.serving.predict_proba(texts)
        probs = dict.fromkeys(thresholds, semantic)
        probs["serving"] = original
        scores, masks, details = {}, {}, {}
        for key, t in thresholds.items():
            if key == "serving":
                domain = original.max(axis=1)
            else:
                domain = self.domain(key, x, texts, semantic)
            scores[key], masks[key] = metrics(
                rows,
                self.classes,
                probs[key],
                domain,
                t,
                0.65 if key == "serving" else 0.68,
            )
            details[key + "_score"] = domain
            details[key + "_accepted"] = masks[key]
        np.savez(
            OUT / "predictions.npz",
            classes=self.classes,
            serving=original,
            adapted=semantic,
            **details,
        )
        labels = {
            name: classification(rows, self.classes, probs[name])
            for name in ("serving", "adapted")
        }
        paired = compare(rows, self.classes, probs, masks)
        resources, memory = self.costs(thresholds, rows)
        checks = advance(scores, labels, paired, resources, winner)
        save(
            OUT / "results.json",
            {
                "winner": winner,
                "scores": scores,
                "labels": labels,
                "paired": paired,
                "costs": resources,
                "study_memory_bytes": memory,
                "checks": checks,
                "passed": all(checks.values()),
            },
        )
        save(
            OUT / "checksums.json",
            {p.name: digest(p.read_bytes()) for p in sorted(OUT.iterdir())},
        )
        print("Failed gates", [k for k, v in checks.items() if not v])


def run():
    study = Study()
    OUT.mkdir()
    start = perf_counter()
    study.fit()
    seconds = perf_counter() - start
    dev = study.select("dev")
    winner = min(dev, key=lambda k: dev[k]["objective"])
    cal = study.select("cal")
    selection = {
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "manifest": MANIFEST,
        "head": HEAD_SHA,
        "fit_and_encode_seconds": seconds,
        "winner": winner,
        "dev": dev,
        "cal": cal,
    }
    save(OUT / "selection.json", selection)
    print("Locked", winner, cal[winner]["threshold"], flush=True)
    study.final(json.loads((OUT / "selection.json").read_text(encoding="utf8")))


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        run()
