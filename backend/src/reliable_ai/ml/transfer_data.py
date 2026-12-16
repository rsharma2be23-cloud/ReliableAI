"""Frozen Phase 25 inputs. Only the explicit fetch command uses the network."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from urllib.request import urlopen

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split

from reliable_ai.ml.dataset import PROJECT_ROOT, read_csv_rows
from reliable_ai.ml.robustness import canonical, exclude, overlaps, partitions
from reliable_ai.ml.study_cases import EXAMPLES, UNRELATED

LAB = PROJECT_ROOT / "artifacts" / "phase25"
DATA = PROJECT_ROOT / "data" / "processed"
BASE = PROJECT_ROOT / "models" / "intent_classifier.joblib"
BANK = "https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data"
CLINC = "https://raw.githubusercontent.com/clinc/oos-eval/828f8093932c8fe6ca7936c3d2e52903b1c523de/data"
MINI = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
SOURCES = {
    "train.csv": (
        BANK,
        "b06e26ac675513959a63135f11b94ea7786ed02da65db93a5650d8838cbc664b",
    ),
    "test.csv": (
        BANK,
        "d12d6e3bc4c3103966ae786dc435913c0c563dfa328f5a3646d0e62cfeeb474d",
    ),
    "data_full.json": (
        CLINC,
        "36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0",
    ),
    "model_quint8_avx2.onnx": (
        MINI + "/onnx",
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    ),
    "tokenizer.json": (
        MINI,
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
}
LOCAL = {
    BASE: "34e4cfa7f2616199d1a28f8428a006676fd06d7d209fbd7abc46fdf6d171791e",
    DATA
    / "train.csv": "1b4771f9c255bcdf2e807c4b487ca3dc1d7ec6563e4b5347bf8d8429c1c7409c",
    DATA
    / "validation.csv": "7af3edf2074a3712cace30fafc65d78ef73ca3b6d0fb42ca4cf8f9d47ccfd46c",
    DATA
    / "test.csv": "cbf1f83a716c417e203170cb5ca43aa07e9e6c1ea087e7698116a96f359418bc",
}
# Source label, allowed target and positive evidence required in the utterance.
RULES = {
    "terminate_account": ("delete_account", r"\baccount\b"),
    "edit_personal_details": (
        "edit_account",
        r"\b(details|name|information|profile)\b",
    ),
    "Refund_not_showing_up": ("track_refund", r"\brefund\b"),
    "order_status": ("track_order", r"\b(order|package|shipment|parcel)\b"),
}
OOD = {"exchange_rate", "cash_withdrawal_charge", "weather", "recipe"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_inputs(fetch=False):
    if fetch:
        LAB.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in SOURCES.items():
        path = LAB / name
        if fetch and not path.exists():
            with urlopen(f"{url}/{name}", timeout=90) as response:
                data = response.read(25_000_000)
            if digest(data) != expected:
                raise ValueError(f"Download mismatch for {name}")
            with path.open("xb") as dst:
                dst.write(data)
    files = LOCAL | {LAB / name: sha for name, (_, sha) in SOURCES.items()}
    for path, expected in files.items():
        if digest(path.read_bytes()) != expected:
            raise ValueError(f"Unexpected asset {path.name}")
    return {
        path.relative_to(PROJECT_ROOT).as_posix(): sha for path, sha in files.items()
    }


def mapped(text, label, test):
    if re.search(r"@|https?://|\d{4}", text, re.IGNORECASE):
        return None
    if test and label in OOD:
        return (text, None)
    if label not in RULES or re.search(
        r"\b(ad+ress|shipping address|pin|password|cancel)\b", text, re.IGNORECASE
    ):
        return None
    target, pattern = RULES[label]
    if re.search(pattern, text, re.IGNORECASE):
        return text, target
    return None


def external(split):
    with (LAB / f"{split}.csv").open(encoding="utf-8-sig", newline="") as f:
        bank = [(r["text"], r["category"]) for r in csv.DictReader(f)]
    clinc = json.loads((LAB / "data_full.json").read_text(encoding="utf-8"))[split]
    return [
        row for x, label in bank + clinc if (row := mapped(x, label, split == "test"))
    ]


def unique(rows):
    """Retain first of nearby external examples, preserving test priority."""
    keys = [canonical(x) for x, _ in rows]
    features = TfidfVectorizer(
        analyzer="char", ngram_range=(4, 4), binary=True, use_idf=False
    )
    matrix = features.fit_transform(keys)
    similarity = (matrix @ matrix.T).tocsr()
    kept = set()
    seen = set()
    for i, key in enumerate(keys):
        row = similarity.getrow(i)
        if key not in seen and kept.isdisjoint(row.indices[row.data >= 0.88]):
            kept.add(i)
            seen.add(key)
    return sorted(kept)


def stratify(rows, fraction):
    return train_test_split(
        rows, test_size=fraction, random_state=42, stratify=[y for _, y in rows]
    )


def split():
    train, dev, cal, tests, reject, audit = partitions(DATA)
    tests["frozen_v3"] = [(texts[-1], y) for y, texts in EXAMPLES.items()]
    ood = {
        "ambiguous": reject[:4],
        "prior_unrelated": reject[4:],
        "frozen_unrelated": [(x, None) for x in UNRELATED],
    }
    probes = [(x, y) for y, group in EXAMPLES.items() for x in group] + ood[
        "frozen_unrelated"
    ]
    train, dev, cal = [exclude(rows, probes) for rows in (train, dev, cal)]
    legacy = [
        r["instruction"]
        for name in ("train", "validation", "test")
        for r in read_csv_rows(DATA / f"{name}.csv")
    ]
    legacy.extend(x for x, _ in probes + reject + tests["field_v1"] + tests["shift_v2"])
    final, pool = external("test"), external("train")
    combined = final + pool
    hit = overlaps([x for x, _ in combined], legacy)
    exact = set(map(canonical, legacy))
    clean = [(i, r) for i, r in enumerate(combined) if not hit[i]]
    keep = [clean[i] for i in unique([r for _, r in clean])]
    held = [r for i, r in keep if i < len(final)]
    tests["external"] = [r for r in held if r[1]]
    ood["external_ood"] = [r for r in held if not r[1]]
    extra, rest = stratify([r for i, r in keep if i >= len(final)], 0.4)
    ext_dev, ext_cal = stratify(rest, 0.5)
    parts = {
        "train": train,
        "dev": dev,
        "cal": cal,
        "extra": extra,
        "ext_dev": ext_dev,
        "ext_cal": ext_cal,
    }
    audit.update(
        external_pool=len(pool),
        external_test_pool=len(final),
        legacy_hits=int(sum(hit)),
        legacy_exact=sum(canonical(x) in exact for x, _ in combined),
        internal_hits=len(clean) - len(keep),
    )
    manifest = {}
    for key, rows in (parts | tests | ood).items():
        manifest[key] = {
            "n": len(rows),
            "labels": dict(Counter(y or "reject" for _, y in rows)),
            "sha256": digest(json.dumps(rows).encode()),
        }
    return parts, tests, ood, {"filters": audit, "manifest": manifest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    inputs = verify_inputs(args.fetch)
    audit = split()[-1]
    payload = json.dumps({"inputs": inputs, **audit}, indent=2, sort_keys=True)
    with (LAB / "protocol.json").open("x", encoding="utf-8", newline="\n") as f:
        f.write(payload)
