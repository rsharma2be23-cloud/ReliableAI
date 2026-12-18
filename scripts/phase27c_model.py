"""Research-only calibrated classifiers for seven action contracts."""

import argparse
import json
import pickle
import re
import sys
from time import perf_counter_ns

import numpy as np
from scipy.special import softmax
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support, log_loss
from sklearn.pipeline import FeatureUnion
from sklearn.preprocessing import normalize

from phase27c_data import LAB, CACHE, LABELS, LOOK, CHECK, verified, digest

NAMES = ("tfidf", "minilm", "prototype", "ensemble")
CLASSES = sorted(LABELS.values())
ASSETS = {
    "model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def peak():
    if sys.platform == "win32":
        import ctypes

        info = (ctypes.c_size_t * 10)()
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(info), ctypes.sizeof(info)
        ):
            raise OSError("Process memory unavailable")
        return int(info[1])
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


class Encoder:
    """Same quantized graph, pooling and truncation as the Phase 25 study."""

    def __init__(self, cache):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, expected in ASSETS.items():
            if digest((cache / name).read_bytes()) != expected:
                raise ValueError("Encoder asset drift")
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(cache / "model_quint8_avx2.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )
        self.tokens = Tokenizer.from_file(str(cache / "tokenizer.json"))
        self.tokens.no_padding()
        self.tokens.enable_truncation(max_length=256)

    def __call__(self, text):
        ids = np.array([self.tokens.encode(text).ids], dtype=np.int64)
        states = self.session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        return normalize(states.mean(axis=1))[0]


def clean(text):
    return re.sub(r"\bord-[a-z0-9_-]+\b", "reference", text.lower())


def head(features, y):
    return LogisticRegression(
        class_weight="balanced", C=10, max_iter=1000, random_state=42
    ).fit(features, y)


class Classifier:
    def __init__(self, name, rows, cache=CACHE, agreement=False):
        if name not in NAMES:
            raise ValueError(name)
        self.name = name
        self.assets = 0
        self.parts = {}
        y = np.array([r[3] for r in rows])
        if list(np.unique(y)) != CLASSES:
            raise ValueError("Missing class")
        texts = [clean(r[1]) for r in rows]
        if name in ("tfidf", "ensemble") or agreement:
            vec = FeatureUnion(
                [
                    ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                    (
                        "char",
                        TfidfVectorizer(
                            analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
                        ),
                    ),
                ]
            )
            self.parts["sparse"] = (vec, head(vec.fit_transform(texts), y))
        if name != "tfidf" or agreement:
            self.encoder = Encoder(cache)
            self.assets = sum((cache / n).stat().st_size for n in ASSETS)
            x = np.stack([self.encoder(t) for t in texts])
            if name == "prototype":
                self.parts["centers"] = normalize(
                    np.stack([x[y == c].mean(axis=0) for c in CLASSES])
                )
            else:
                self.parts["dense"] = head(x, y)

    def predict(self, text):
        text = clean(text)
        probs = []
        if "sparse" in self.parts:
            vec, lr = self.parts["sparse"]
            probs.append(lr.predict_proba(vec.transform([text]))[0])
        if self.assets:
            x = self.encoder(text)
            if "centers" in self.parts:
                probs.append(softmax(10 * self.parts["centers"].dot(x)))
            else:
                probs.append(self.parts["dense"].predict_proba(x[None, :])[0])
        primary = (
            np.mean(probs, axis=0)
            if self.name == "ensemble"
            else probs[0 if self.name == "tfidf" else -1]
        )
        primary = np.asarray(primary, dtype=np.float64)
        return primary / primary.sum(), len(probs) == 2 and probs[0].argmax() == probs[
            1
        ].argmax()


def scaled(p, temp):
    return softmax(np.log(np.maximum(p, 1e-12)) / temp, axis=-1)


def metrics(rows, p):
    y = np.array([r[3] for r in rows])
    pred = np.array(CLASSES)[p.argmax(axis=1)]
    pr, rc, f1, n = precision_recall_fscore_support(
        y, pred, labels=CLASSES, zero_division=0
    )
    good = pred == y
    conf = p.max(axis=1)
    correct = np.eye(len(CLASSES))[[CLASSES.index(x) for x in y]]
    ece = 0
    for i in range(10):
        keep = np.minimum(9, (10 * conf).astype(int)) == i
        if keep.any():
            ece += keep.mean() * abs(conf[keep].mean() - good[keep].mean())
    reads = np.isin(y, [LOOK, CHECK])
    emitted = np.isin(pred, [LOOK, CHECK])
    return dict(
        n=len(y),
        accuracy=float(good.mean()),
        macro_f1=float(f1.mean()),
        classes={
            k: [float(a), float(b), int(c)] for k, a, b, c in zip(CLASSES, pr, rc, n)
        },
        brier=float(((p - correct) ** 2).sum(axis=1).mean()),
        ece=float(ece),
        nll=float(log_loss(y, p, labels=CLASSES)),
        reads_correct_emitted_required=[
            int(sum(good & reads)),
            int(emitted.sum()),
            int(reads.sum()),
        ],
        unsupported_read=int(sum((y == "unsupported") & emitted)),
        risk_coverage=[
            [v, int(sum(conf >= v)), int(sum((conf >= v) & ~good))]
            for v in (0.35, 0.5, 0.65, 0.8)
        ],
    )


def measure(name):
    mem = peak()
    model = Classifier(name, verified("train"))
    size = model.assets + len(pickle.dumps(model.parts, protocol=5))
    dev = verified("dev")
    for r in dev[:8]:
        model.predict(r[1])
    times = []
    outputs = {}
    for split, rows in [("dev", dev), ("cal", verified("cal"))]:
        preds = []
        for r in rows:
            start = perf_counter_ns()
            probs, agree = model.predict(r[1])
            times.append(perf_counter_ns() - start)
            preds.append(probs)
        outputs[split] = np.array(preds)
    observed = peak()
    y = [x[3] for x in rows]
    temp = min(
        [0.5, 0.75, 1, 1.5, 2],
        key=lambda t: log_loss(y, scaled(outputs["cal"], t), labels=CLASSES),
    )
    summary = dict(
        name=name,
        size=size,
        peak=observed,
        before_peak=mem,
        temperature=temp,
        ns=times,
        times_ms=(np.percentile(times, [50, 95, 99]) / 1e6).tolist(),
    )
    for split, p in outputs.items():
        items = verified(split)
        summary[split] = dict(
            raw=metrics(items, p),
            calibrated=metrics(items, scaled(p, temp)),
            probabilities=p.tolist(),
        )
    with (LAB / f"{name}-final.json").open("x") as f:
        json.dump(summary, f, allow_nan=False)
    print(
        name,
        temp,
        size,
        observed,
        summary["times_ms"],
        summary["dev"]["calibrated"]["accuracy"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=NAMES)
    measure(parser.parse_args().name)
