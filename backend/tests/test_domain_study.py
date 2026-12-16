"""Small offline examples. No model downloads or frozen test reads."""

import numpy as np
import pytest
from reliable_ai.ml.domain_data import Row
from reliable_ai.ml.domain_metrics import acceptance, advance, choose, metrics
from reliable_ai.ml.domain_probes import SUPPORTED
from reliable_ai.ml.domain_study import Study, load_head, vectors
from reliable_ai.ml.transfer_data import digest


def test_ambiguous_or_outside_domain_blocked_despite_confidence():
    p = np.array([[0.99, 0.01], [0.68, 0.32], [0.66, 0.34]])
    assert acceptance(p, np.array([0.2, 0.5, 0.95]), 0.5).tolist() == [
        False,
        True,
        False,
    ]
    with pytest.raises(ValueError, match="Non-finite"):
        acceptance(p, np.array([0.5, 0.2, np.nan]), 0.5)


def test_cutoff_preserves_coverage_even_if_zero_errors_unattainable():
    kinds = np.array(["supported"] * 5 + ["far", "near", "ambiguous"])
    p = np.tile([0.9, 0.1], (8, 1))
    d = np.array([0.9, 0.9, 0.9, 0.75, 0.5, 0.8, 0.6, 0.3])
    choice = choose(kinds, kinds == "supported", p, d)
    assert choice["threshold"] == 0.75
    assert choice["objective"][0] > 0
    d[4] = 0.70
    assert choose(kinds, kinds == "supported", p, d)["threshold"] == 0.70


def test_only_selection_folds_allowed():
    with pytest.raises(ValueError, match="partition"):
        Study.select(None, "test")


def test_model_hash_shape_and_nonfinite(tmp_path):
    path = tmp_path / "weights.npz"
    x = np.zeros((27, 384))
    np.savez(path, labels=sorted(SUPPORTED), coef=x, intercept=np.zeros(27))
    assert load_head(path, digest(path.read_bytes()))[1].shape == (27, 384)
    with pytest.raises(ValueError, match="checksum"):
        load_head(path, "0" * 64)
    x[1, 0] = np.nan
    for bad in (x, x[:26]):
        np.savez(path, labels=sorted(SUPPORTED), coef=bad, intercept=np.zeros(27))
        with pytest.raises(ValueError, match="Incompatible"):
            load_head(path, digest(path.read_bytes()))


def test_cache_integrity_and_reuse(monkeypatch, tmp_path):
    monkeypatch.setattr("reliable_ai.ml.domain_study.ROOT", tmp_path)
    rows = [Row("buy the book", "place_order", "simulated", "order")]
    data = vectors(lambda _: np.eye(1, 384), "train", rows)
    assert np.array_equal(data, vectors(None, "train", rows))
    next(tmp_path.glob("*.npy")).write_bytes(b"damaged")
    with pytest.raises(ValueError, match="cache"):
        vectors(None, "train", rows)


def test_head_and_margin_match_reference():
    study = object.__new__(Study)
    study.coef = np.eye(2)
    study.bias = np.zeros(2)
    p = study.probabilities(np.array([[np.log(4), 0]]))
    np.testing.assert_allclose(p, [[0.8, 0.2]])
    np.testing.assert_allclose(study.domain("margin", None, None, p), [0.6])
    study.centers = np.eye(2)
    np.testing.assert_allclose(
        study.domain("prototype", np.array([[0.6, 0.8]]), None, p), [0.8]
    )
    with pytest.raises(ValueError, match="Unknown"):
        study.domain("unknown", None, None, p)


def test_domain_metrics_and_precise_denominators():
    rows = [
        Row("x", y, s, "topic")
        for y, s in zip(
            ["place_order", "cancel_order", "near", "far", "ambiguous"],
            ["bank", "simulated", "bank", "clinc", "clinc"],
        )
    ]
    classes = np.array(["place_order", "cancel_order"])
    p = np.tile([0.95, 0.05], (5, 1))
    result, mask = metrics(
        rows, classes, p, np.array([0.8, 0.7, 0.9, 0.1, 0.2]), 0.75, 0.68
    )
    assert mask.tolist() == [True, False, True, False, False]
    assert result["domain_fpr95"] == pytest.approx(1 / 3)
    assert result["support"]["accepted_accuracy"] == 1
    assert result["support"]["false_rejected"] == 1
    assert result["simulated"]["accepted_accuracy"] is None
    assert result["negatives"]["all"]["fpr"] == pytest.approx(1 / 3)
    assert result["negatives"]["near"]["rejection"] == 0


def test_rejects_candidate_that_discards_legitimate_queries():
    def reports(coverage, fpr):
        group = {"coverage": coverage, "accepted_accuracy": 1, "wrong": 0}
        return {
            "support": group,
            "public": group,
            "simulated": group,
            "negatives": {
                g: {"fpr": fpr, "accepted": 0}
                for g in ("all", "near", "far", "ambiguous")
            },
        }

    scores = {
        "serving": reports(0.3, 0.04),
        "adapted": reports(0.8, 0.2),
        "binary": reports(0.4, 0),
    }
    labels = {
        k: {"support": {"accuracy": v, "macro_f1": v}}
        for k, v in (("serving", 0.5), ("adapted", 0.9))
    }
    paired = {
        "binary": {
            "serving": {"correct_accept": {"ci95_pp": [1, 2]}},
            "adapted": {"rejection": {"ci95_pp": [1, 2]}},
        }
    }
    result = advance(
        scores, labels, paired, {"binary": {"ms": [2, 4, 6], "bytes": 100}}, "binary"
    )
    assert {k for k, v in result.items() if not v} == {
        "coverage",
        "public",
        "simulated",
    }
