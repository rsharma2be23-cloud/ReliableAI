"""Decision metrics and preregistered advancement rules for the offline study."""

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve

from reliable_ai.ml.semantic_study import delta, score

FAMILIES = ("binary", "hybrid", "prototype", "margin")
GROUPS = ("near", "far", "ambiguous")
LIMITS = (0.05, 0.02, 0.10, 0.05)


def acceptance(probabilities, domain, cutoff, floor=0.68):
    if not np.isfinite(domain).all() or not np.isfinite(probabilities).all():
        raise ValueError("Non-finite prediction")
    return (probabilities.max(axis=1) >= floor) & (domain >= cutoff)


def choose(kinds, hit, probabilities, domain):
    """Empirical constrained selection. Never use the final evaluation here."""
    supported = kinds == "supported"
    minimum = 0.8 * (probabilities[supported].max(axis=1) >= 0.68).sum()
    options = []
    for i in range(101):
        take = acceptance(probabilities, domain, i / 100)
        if take[supported].sum() < minimum:
            continue
        rates = [take[kinds == g].mean() for g in GROUPS]
        rates.append((take & ~hit)[supported].mean())
        excess = sum(max(0.0, float(r) - limit) for r, limit in zip(rates, LIMITS))
        correct = int((take & hit & supported).sum())
        errors = int(take.sum()) - correct
        options.append((excess, -correct, errors, -i))
    if not options:
        raise ValueError("No coverage-preserving threshold")
    best = min(options)
    return {"objective": list(best), "threshold": -best[-1] / 100}


def operating_point(take, hit, idx):
    accepted = int(take[idx].sum())
    wrong = int((take & ~hit)[idx].sum())
    return {
        "n": int(idx.sum()),
        "accepted": accepted,
        "wrong": wrong,
        "coverage": float(take[idx].mean()),
        "false_rejected": int(idx.sum()) - accepted,
        "accepted_accuracy": 1 - wrong / accepted if accepted else None,
    }


def metrics(rows, classes, probabilities, domain, t, floor):
    labels = np.array([r.label for r in rows])
    kinds = np.array([r.kind for r in rows])
    pos = kinds == "supported"
    sim = np.array([r.source == "simulated" for r in rows])
    take = acceptance(probabilities, domain, t, floor)
    hit = classes[probabilities.argmax(axis=1)] == labels
    fpr, tpr, _ = roc_curve(pos, domain, drop_intermediate=False)
    result = {
        "threshold": t,
        "confidence_floor": floor,
        "domain_auroc": float(roc_auc_score(pos, domain)),
        "domain_auprc": float(average_precision_score(pos, domain)),
        "domain_fpr95": float(fpr[tpr >= 0.95][0]),
        "support": operating_point(take, hit, pos),
        "public": operating_point(take, hit, pos & ~sim),
        "simulated": operating_point(take, hit, pos & sim),
        "negatives": {},
        "selective_curve": [],
    }
    for g in (*GROUPS, "all"):
        mask = ~pos if g == "all" else kinds == g
        result["negatives"][g] = {
            "n": int(mask.sum()),
            "accepted": int(take[mask].sum()),
            "fpr": float(take[mask].mean()),
            "rejection": float(1 - take[mask].mean()),
        }
    for i in range(101):
        mask = acceptance(probabilities, domain, i / 100, floor)
        risk = 1 - float(hit[mask & pos].mean()) if (mask & pos).any() else None
        result["selective_curve"].append(
            [i / 100, float(mask[pos].mean()), risk, float(mask[~pos].mean())]
        )
    return result, take


def classification(rows, classes, p):
    result = {}
    for name in ("support", "public", "simulated"):
        mask = np.array(
            [
                r.kind == "supported"
                and (
                    name == "support"
                    or (r.source == "simulated") == (name == "simulated")
                )
                for r in rows
            ]
        )
        labels = np.array([r.label for r in rows])
        result[name] = score(labels[mask], classes, p[mask])
    return result


def compare(rows, classes, probs, masks):
    labels = np.array([r.label for r in rows])
    kinds = np.array([r.kind for r in rows])
    pos = kinds == "supported"
    hits = {k: classes[p.argmax(axis=1)] == labels for k, p in probs.items()}
    pairs = {}
    for k, mask in masks.items():
        if k == "serving":
            continue
        pairs[k] = {}
        for base in ("serving", "adapted"):
            b = masks[base]
            outcomes = {
                "accuracy": (hits[k][pos], hits[base][pos]),
                "coverage": (mask[pos], b[pos]),
                "correct_accept": ((mask & hits[k])[pos], (b & hits[base])[pos]),
                "rejection": (~mask[~pos], ~b[~pos]),
                "near_rejection": (~mask[kinds == "near"], ~b[kinds == "near"]),
            }
            pairs[k][base] = {name: delta(*diff) for name, diff in outcomes.items()}
    return pairs


def advance(scores, classification, paired, resources, winner):
    base, adapted, candidate = [scores[k] for k in ("serving", "adapted", winner)]
    old, new = [classification[k]["support"] for k in ("serving", "adapted")]
    supported = candidate["support"]
    a, b, c = [m["negatives"] for m in (base, adapted, candidate)]
    checks = {
        "accuracy": new["accuracy"] > old["accuracy"],
        "macro_f1": new["macro_f1"] > old["macro_f1"],
        "coverage": supported["coverage"]
        >= max(base["support"]["coverage"], 0.8 * adapted["support"]["coverage"]),
        "public": candidate["public"]["coverage"]
        >= 0.75 * adapted["public"]["coverage"],
        "simulated": candidate["simulated"]["coverage"]
        >= 0.75 * adapted["simulated"]["coverage"],
        "accepted_accuracy": (supported["accepted_accuracy"] or 0) >= 0.95,
        "supported_errors": supported["wrong"] <= base["support"]["wrong"],
        "overall_fpr": c["all"]["fpr"] <= a["all"]["fpr"] + 0.01,
        "halve_fpr": c["all"]["fpr"] <= b["all"]["fpr"] / 2,
        "near": c["near"]["fpr"] <= a["near"]["fpr"] + 0.02,
        "far": c["far"]["fpr"] <= a["far"]["fpr"] + 0.01,
        "ambiguous": c["ambiguous"]["accepted"] <= a["ambiguous"]["accepted"],
        "correct_accept_ci": paired[winner]["serving"]["correct_accept"]["ci95_pp"][0]
        > 0,
        "rejection_ci": paired[winner]["adapted"]["rejection"]["ci95_pp"][0] > 0,
        "latency": resources[winner]["ms"][1] <= 10,
        "size": resources[winner]["bytes"] <= 35_000_000,
    }
    return checks
