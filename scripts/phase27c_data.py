"""Build private, hash-bound action partitions. Never export source messages."""

from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from phase27b_freeze import (
    history,
    normalized,
    grams,
    dump,
    digest,
    STATES,
    LOOK,
    CHECK,
    WRITE,
)

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "artifacts/phase27c"
PRIOR = ROOT / "artifacts/phase27b"
CACHE = ROOT.parent / "ReliableAI-Phase25/artifacts/phase25"
SPLITS = ("train", "dev", "cal", "test")
LABELS = dict(
    zip("LEWCSDU", (LOOK, CHECK, WRITE, "clarify", "support", "decline", "unsupported"))
)
ORDERS = {s.name: s.order for s in STATES}
CLINC = "36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0"
MANIFEST = ROOT / "docs/phase27c_manifest.json"


def authored():
    for line in (
        (ROOT / "scripts/phase27c_cases.txt")
        .read_text(encoding="utf-8-sig")
        .splitlines()
    ):
        if "|" not in line:
            assert line in SPLITS
            split = line
            continue
        head, *variants = line.split("|")
        role, family = head.split()
        code, _, state = role.partition(":")
        state = state or "eligible"
        for msg in variants:
            yield (
                split,
                [
                    "authored",
                    msg.replace("#", ORDERS[state]),
                    state,
                    LABELS[code],
                    split + "-" + code + "-" + family,
                ],
            )


def training(cache=CACHE):
    raw = (cache / "data_full.json").read_bytes()
    if digest(raw) != CLINC:
        raise ValueError("CLINC drift")
    rows = []
    for msg, label in json.loads(raw)["train"]:
        if (
            label == "order_status"
            and re.search(r"\b(order|package|shipment|parcel)\b", msg, re.I)
            and not re.search(
                r"\d|@|https?|cancel|change|payment|address|pin |password|refund",
                msg,
                re.I,
            )
        ):
            rows.append(
                [
                    "clinc",
                    msg + " " + ORDERS["eligible"],
                    "eligible",
                    LOOK,
                    "clinc-train",
                ]
            )
    for line in (
        (ROOT / "scripts/phase27b_cases.txt")
        .read_text(encoding="utf-8-sig")
        .splitlines()[1:]
    ):
        if "|" not in line:
            break
        label, state, msg = line.split("|")
        rows.append(
            [
                "legacy-dev",
                msg.replace("#", ORDERS[state]),
                state,
                label,
                "prior-development",
            ]
        )
    rows.extend(row for split, row in authored() if split == "train")
    return rows


def public():
    old = json.loads((ROOT / "docs/phase27b_manifest.json").read_bytes())
    for file, expected in old["raw"].items():
        path = PRIOR / file
        assert digest(path.read_bytes()) == expected
        for row in csv.DictReader(path.open(encoding="utf-8-sig")):
            label = row["label"]
            if label == "ORDER_STATUS":
                action = LOOK
            elif label in {"DELAY_IN_DELIVERY", "DELAY_IN_PARCEL"}:
                action = "clarify"
            elif label in {
                "MATTRESS_COST",
                "RESUME_DELIVERY",
                "CANCEL_ORDER",
                "MODIFY_ADDRESS",
                "CHECK_PINCODE",
                "PAYMENT_AND_BILL",
                "RETURN_EXCHANGE",
                "CHAT_WITH_AGENT",
                "SIZE_CUSTOMIZATION",
                "DISTRIBUTORS",
                "WRONG_SCORES",
                "CHECK_DEPOSIT_STATUS",
                "EMI",
                "ORDER_TAKING",
            }:
                action = "unsupported"
            else:
                continue
            msg = " ".join(row["sentence"].split())
            if (
                re.search(r"@|https?|[<>]|\+|\d{7}", msg, re.I)
                or not 10 <= len(msg) <= 190
            ):
                continue
            msg = re.sub(r"\d+", "some", msg)
            val = int(digest(normalized(msg).encode()), 16)
            split = "test" if "_test" in file else ("cal" if val % 2 else "dev")
            if action == LOOK or (action == "unsupported" and val % 3 == 0):
                msg += " " + ORDERS["eligible"]
            yield (
                split,
                [
                    "hint-test" if split == "test" else "hint-train",
                    msg,
                    "eligible",
                    action,
                    file + "-" + label,
                ],
            )


def verified(split):
    ref = json.loads(MANIFEST.read_bytes())["splits"][split]
    raw = (LAB / f"{split}.json").read_bytes()
    if digest(raw) != ref["sha256"]:
        raise ValueError("Partition drift")
    return json.loads(raw)


def freeze():
    # Reuse is restricted to training. Index prospective items only.
    from collections import defaultdict

    original = {normalized(t) for t in history()}
    for n in ("development", "calibration", "holdout"):
        original.update(
            normalized(r[1]) for r in json.loads((PRIOR / f"{n}.json").read_bytes())
        )
    parts = {"train": training()}
    pool = [(s, r) for s, r in authored() if s != "train"] + sorted(
        public(), key=lambda v: digest(dump(v))
    )
    keys = [normalized(r[1]) for _, r in pool]
    bags = [grams(t) for t in keys]
    index = defaultdict(list)
    for i, bag in enumerate(bags):
        for token in bag:
            index[token].append(i)
    blocked = {}

    def add(text, src):
        bag = grams(text)
        matches = Counter(i for token in bag for i in index[token] if i not in blocked)
        for i, n in matches.items():
            if keys[i] == text or n >= 0.8 * (len(bags[i]) + len(bag) - n):
                blocked[i] = src + ("_exact" if keys[i] == text else "_near")

    for text in sorted(original):
        add(text, "historical")
    for r in parts["train"]:
        add(normalized(r[1]), "training")
    removed = Counter()
    for name in SPLITS[1:]:
        selected = parts[name] = []
        for i, (split, row) in enumerate(pool):
            if split != name:
                continue
            if i in blocked:
                removed[split + "_" + blocked[i]] += 1
                continue
            if row[0].startswith("hint") and row[3] != LOOK:
                cap = 8 if row[3] == "unsupported" else 5
                if sum(r[0] == row[0] and r[3] == row[3] for r in selected) >= cap:
                    continue
            selected.append(row)
            add(keys[i], "earlier")
    out = dict(
        history=len(original),
        history_sha256=digest(dump(sorted(original))),
        removed=dict(removed),
        splits={},
    )
    for split, rows in parts.items():
        raw = dump(rows)
        with (LAB / f"{split}.json").open("xb") as f:
            f.write(raw)
        out["splits"][split] = dict(
            n=len(rows),
            sources=Counter(r[0] for r in rows),
            labels=Counter(r[3] for r in rows),
            sha256=sha256(raw).hexdigest(),
        )
    with MANIFEST.open("xb") as f:
        f.write(dump(out) + b"\n")
    # Blind optional annotation. Only synthetic prompts leave the study partitions.
    with (LAB / "review.csv").open("x", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "fictional_prompt", "reviewer_action", "ambiguous", "notes"])
        for k in LABELS.values():
            for i, r in [
                (i, r)
                for i, r in enumerate(parts["test"])
                if r[0] == "authored" and r[3] == k
            ][:2]:
                w.writerow([i, r[1], "", "", ""])
    print(out)


if __name__ == "__main__":
    freeze()
