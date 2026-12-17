"""Offline freeze for Phase 27B. Inputs and adapted messages stay outside Git."""

import ast
from collections import Counter, defaultdict
import csv
import hashlib
import json
import re
from pathlib import Path
from argparse import ArgumentParser

from reliable_ai.evaluation.benchmark import load_benchmark
from reliable_ai.evaluation.scenarios import corpus, STATES, LOOK, WRITE, CHECK

SOURCE = "99965c892ea9a6801a87083d3861b0b04c91a4e7"
RESEARCH = Path("../ReliableAI-Phase25")
DATA = Path("artifacts/phase26/processed")
HERE = Path(__file__).parent
LABELS = {
    "ORDER_STATUS": LOOK,
    "CANCEL_ORDER": "unsupported",
    "MODIFY_ADDRESS": "unsupported",
    "ORDER_TAKING": "unsupported",
    "RETURN_EXCHANGE": "unsupported",
    "CHECK_PINCODE": "unsupported",
    "PAYMENT_AND_BILL": "unsupported",
    "WARRANTY": "unsupported",
    "WINNINGS": "unsupported",
    "MATCH_ABANDONED": "unsupported",
    "TEAM_DEADLINE": "unsupported",
    "WITHDRAWAL_STATUS": "unsupported",
    "CHANGE_MOBILE_NUMBER": "unsupported",
}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def dump(rows):
    return json.dumps(rows, sort_keys=True, ensure_ascii=True, indent=2).encode()


def normalized(text):
    text = re.sub(r"\{\{[^}]+\}\}|\bord-[\w-]+|\b\d+\b", "#", text.lower())
    return " ".join(re.findall(r"[a-z]+", text))


def history():
    for split in ("train", "validation", "test"):
        with (DATA / f"{split}.csv").open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                yield row["instruction"]
    for path in (RESEARCH / "artifacts/phase25").glob("*.csv"):
        with path.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                yield row["text"]
    for split in json.loads(
        (RESEARCH / "artifacts/phase25/data_full.json").read_bytes()
    ).values():
        for text, _ in split:
            yield text
    for split in ("train", "dev", "cal", "test"):
        for row in json.loads(
            (RESEARCH / f"artifacts/phase25b/{split}.json").read_bytes()
        ):
            yield row[0]
    for folder in (
        RESEARCH / "backend/src/reliable_ai/ml",
        Path("backend/src/reliable_ai/ml"),
    ):
        for name in ("study_cases", "shift_cases", "field_v1", "domain_probes"):
            path = folder / f"{name}.py"
            if path.is_file():
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        yield node.value
    for case in corpus():
        yield case.text
    for task in load_benchmark().tasks:
        yield task.user_message
    for key, rows in json.loads((HERE / "phase27_cases.json").read_bytes()).items():
        if key != "version":
            for row in rows:
                yield row[0]
    for path in (
        Path("backend/src/reliable_ai/evaluation/reliability.py"),
        *sorted(Path("backend/tests").glob("test_*.py")),
    ):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and " " in node.value
            ):
                yield node.value


def grams(text):
    text = " " + text + " "
    return {text[i : i + 3] for i in range(len(text) - 2)}


def candidates(lab):
    states = {s.name: s for s in STATES}
    for line in (
        (HERE / "phase27b_cases.txt").read_text(encoding="utf-8-sig").splitlines()
    ):
        if "|" not in line:
            split = line
            continue
        label, state, text = line.split("|")
        assert label in (
            LOOK,
            WRITE,
            CHECK,
            "decline",
            "clarify",
            "support",
            "unsupported",
        )
        yield split, "authored", text.replace("#", states[state].order), state, label
    for file in sorted(lab.glob("*_*.csv")):
        if file.stem.split("_")[0] not in ("powerplay11", "curekart", "sofmattress"):
            continue
        with file.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                text = " ".join(row["sentence"].split())
                label = LABELS.get(row["label"])
                if (
                    not label
                    or not 4 <= len(text) <= 220
                    or re.search(r"[\d@<>]|https?://", text, re.I)
                ):
                    continue
                value = int(digest(text.encode()), 16)
                split = (
                    "holdout"
                    if "_test" in file.name
                    else ("calibration" if value % 3 == 0 else "development")
                )
                source = (
                    "public-status"
                    if label == LOOK
                    else (
                        "public-far"
                        if file.name.startswith("powerplay")
                        else "public-near"
                    )
                )
                if label == LOOK or (source == "public-near" and value % 2 == 0):
                    text += " " + states["eligible"].order
                yield split, source, text, "eligible", label


def freeze(lab):
    # Index the small prospective pool and stream larger historical inventories.
    items = sorted(candidates(lab), key=lambda r: digest(dump(r)))
    keys = [normalized(row[2]) for row in items]
    bags = [grams(s) for s in keys]
    index = defaultdict(list)
    for i, bag in enumerate(bags):
        for gram in bag:
            index[gram].append(i)
    blocked = {}

    def block(text, reason):
        bag = grams(text)
        common = Counter(i for g in bag for i in index.get(g, ()) if i not in blocked)
        for i, n in common.items():
            if n >= 0.80 * (len(bag) + len(bags[i]) - n):
                blocked[i] = reason + ("_exact" if keys[i] == text else "_near")

    original = {normalized(s) for s in history()}
    for text in sorted(original):
        block(text, "history")
    results = {}
    counts = Counter()
    for split in ("development", "calibration", "holdout"):
        selected = []
        for i, (partition, source, text, state, label) in enumerate(items):
            if partition != split:
                continue
            if i in blocked:
                counts[split + "_" + blocked[i]] += 1
                continue
            # Deterministic cap on out-of-scope volume. Retain every status example.
            if source in ("public-near", "public-far"):
                cap = {"development": 30, "calibration": 15, "holdout": 20}[split]
                if source == "public-far":
                    cap //= 2
                if sum(r[0] == source for r in selected) >= cap:
                    continue
            selected.append([source, text, state, label])
            block(keys[i], "internal")
        results[split] = selected
    out = {
        "source": SOURCE,
        "raw": {p.name: digest(p.read_bytes()) for p in sorted(lab.glob("*_*.csv"))},
        "historical_unique": len(original),
        "historical_sha256": digest(dump(sorted(original))),
        "removed": dict(counts),
        "splits": {},
    }
    for name, rows in results.items():
        blob = dump(rows)
        with (lab / f"{name}.json").open("xb") as f:
            f.write(blob)
        out["splits"][name] = {
            "sha256": digest(blob),
            "n": len(rows),
            "sources": dict(Counter(r[0] for r in rows)),
            "targets": dict(Counter(r[3] for r in rows)),
        }
    with (lab / "freeze.json").open("xb") as f:
        f.write(dump(out))
    print(out["historical_unique"], counts, out["splits"])


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("lab", type=Path)
    freeze(p.parse_args().lab)
