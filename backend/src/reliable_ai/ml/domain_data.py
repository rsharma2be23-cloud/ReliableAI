"""Build the Phase 25B blind split without using models or predictions."""

import csv
import json
import re
from collections import Counter, defaultdict
from typing import NamedTuple

from reliable_ai.ml.dataset import read_csv_rows
from reliable_ai.ml.domain_probes import AMBIGUOUS, NEAR, SUPPORTED
from reliable_ai.ml.robustness import canonical, overlaps
from reliable_ai.ml.semantic_study import frozen_data, save
from reliable_ai.ml.study_cases import EXAMPLES
from reliable_ai.ml.transfer_data import DATA, LAB, digest, external, unique

ROOT = LAB.parent / "phase25b"
ROLES = ("train", "dev", "cal", "test")
# Two topics per distance occur only at final evaluation.
NEAR_TOPICS = {
    "cancel_transfer",
    "transfer_fee_charged",
    "pending_transfer",
    "international_fees",
    "transactions",
    "freeze_account",
    "cancel_reservation",
}
FAR_TOPICS = {"tell_joke", "timer", "play_music", "directions", "translate", "calories"}
NOVEL = {
    "transfer_timing": "near",
    "change_pin": "near",
    "oil_change_how": "far",
    "next_song": "far",
}
# Within-label zero-based rows reviewed individually. The source label also
# contains policy queries and cancellations, so never project the entire label.
RETURNS = {
    "train": {
        "get_refund": (
            1,
            4,
            6,
            13,
            19,
            20,
            21,
            23,
            25,
            31,
            32,
            33,
            35,
            39,
            42,
            44,
            51,
            53,
            54,
            57,
            60,
            61,
            64,
            69,
            70,
            72,
            73,
            75,
            78,
            79,
            81,
            83,
            92,
            98,
            127,
            128,
            133,
            137,
            141,
            144,
            145,
            150,
            153,
            155,
            156,
            158,
            163,
            167,
        ),
        "check_refund_policy": (14, 26, 28, 34, 47, 80, 139, 166),
        "cancel_order": (
            2,
            9,
            10,
            29,
            36,
            40,
            48,
            56,
            62,
            88,
            90,
            96,
            125,
            126,
            132,
            138,
            147,
            168,
        ),
    },
    "test": {
        "get_refund": (
            1,
            2,
            4,
            6,
            8,
            13,
            14,
            16,
            17,
            19,
            20,
            23,
            24,
            25,
            27,
            28,
            33,
            36,
            37,
            38,
        ),
        "cancel_order": (18, 21, 22, 31, 39),
    },
}


class Row(NamedTuple):
    text: str
    label: str
    source: str
    topic: str

    @property
    def kind(self):
        return "supported" if self.label in SUPPORTED else self.label


def order_key(row):
    return digest(("25b:" + canonical(row.text)).encode())


def candidates():
    clinc = json.loads((LAB / "data_full.json").read_text(encoding="utf8"))
    for split in ("test", "train"):
        with (LAB / f"{split}.csv").open(encoding="utf-8-sig", newline="") as stream:
            bank = [(r["text"], r["category"]) for r in csv.DictReader(stream)]
        refunds = [x for x, y in bank if y == "request_refund"]
        for label, indices in RETURNS[split].items():
            for i in indices:
                yield split, Row(refunds[i], label, "bank", "request_refund")
        for source, items in (("bank", bank), ("clinc", clinc[split])):
            by_topic = defaultdict(list)
            for x, topic in items:
                if re.search(r"@|https?://|\d{4}", x, re.IGNORECASE):
                    continue
                if topic in NEAR_TOPICS:
                    label = "near"
                elif topic in FAR_TOPICS:
                    label = "far"
                elif topic in NOVEL and split == "test":
                    label = NOVEL[topic]
                elif (
                    topic == "order"
                    and re.search(r"\b(order|buy|purchase|reorder)\b", x, re.IGNORECASE)
                    and not re.search(r"\b(price|find|where)\b", x, re.IGNORECASE)
                ):
                    label = "place_order"
                elif topic == "cancel" and re.search(
                    r"\b(that|it|this|request|task|command|input|process)\b",
                    x,
                    re.IGNORECASE,
                ):
                    label = "ambiguous"
                else:
                    continue
                by_topic[topic].append(Row(x, label, source, topic))
            for rows in by_topic.values():
                yield from ((split, r) for r in sorted(rows, key=order_key)[:90])


def build():
    old, tests, negatives = frozen_data()
    # All historical training, diagnostics, augmentation, OOD and transfer inputs.
    legacy = [
        r["instruction"]
        for name in ("train", "validation", "test")
        for r in read_csv_rows(DATA / f"{name}.csv")
    ]
    legacy.extend(x for group in EXAMPLES.values() for x in group)
    legacy.extend(
        x
        for rows in [
            *tests.values(),
            *negatives.values(),
            external("train"),
            external("test"),
        ]
        for x, _ in rows
    )
    held = sorted(set(legacy))
    pool = []
    for i, role in enumerate(("dev", "cal", "test", "test")):
        pool.extend(
            (role, Row(texts[i], label, "simulated", label))
            for label, texts in SUPPORTED.items()
        )
        for label, texts in (("near", NEAR[i]), ("ambiguous", AMBIGUOUS[i])):
            pool.extend((role, Row(x, label, "simulated", label)) for x in texts)
    pool.extend(candidates())
    pool.sort(key=lambda item: item[0] != "test")
    matches = overlaps([r.text for _, r in pool], held)
    clean = [item for item, hit in zip(pool, matches) if not hit]
    keep = unique([(r.text, r.label) for _, r in clean])
    data = {role: [] for role in ROLES}
    incoming = defaultdict(list)
    for i in keep:
        role, row = clean[i]
        if role == "train":
            incoming[(row.topic, row.label)].append(row)
        else:
            data[role].append(row)
    for group in incoming.values():
        for i, row in enumerate(sorted(group, key=order_key)):
            data[("dev", "cal", "train", "train", "train")[i % 5]].append(row)

    # Reuse a bounded sample of the original training fold only.
    by_label = defaultdict(list)
    for x, y in old["train"]:
        by_label[y].append(Row(x, y, "bitext_fit", y))
    if set(by_label) != set(SUPPORTED):
        raise ValueError("Unexpected taxonomy")
    for rows in by_label.values():
        data["train"].extend(sorted(rows, key=order_key)[:48])
    data["train"].extend(Row(x, y, "transfer_fit", y) for x, y in old["extra"])
    return data, {
        "pre_filter": len(pool),
        "historical_matches": int(sum(matches)),
        "internal_matches": len(clean) - len(keep),
    }


def fingerprint(rows):
    return digest(json.dumps(rows, ensure_ascii=True).encode())


def freeze():
    data, audit = build()
    manifest = {"audit": audit}
    for role, rows in data.items():
        manifest[role] = {
            "n": len(rows),
            "kinds": Counter(r.kind for r in rows),
            "labels": Counter(r.label for r in rows),
            "sources": Counter(r.source for r in rows),
            "sha256": fingerprint(rows),
        }
    ROOT.mkdir(parents=True, exist_ok=True)
    for role, rows in data.items():
        save(ROOT / f"{role}.json", rows)
    save(ROOT / "manifest.json", manifest)
    print(fingerprint(manifest))


if __name__ == "__main__":
    freeze()
