import pytest
from reliable_ai.ml.transfer_data import mapped, stratify, unique, verify_inputs


@pytest.mark.parametrize(
    "text,label,target",
    [
        ("Please close my account", "terminate_account", "delete_account"),
        ("Edit my details", "edit_personal_details", "edit_account"),
        ("Refund still missing", "Refund_not_showing_up", "track_refund"),
        ("Locate my package", "order_status", "track_order"),
    ],
)
def test_mapping_requires_source_and_text(text, label, target):
    assert mapped(text, label, False) == (text, target)
    assert mapped(text, "request_refund", True) is None
    assert mapped("ambiguous", label, True) is None


def test_exclude_sensitive_and_conflicting_or_unknown_intents():
    for text in (
        "my account 1234",
        "account x@y",
        "cancel account",
        "account password",
    ):
        assert mapped(text, "terminate_account", True) is None
    assert mapped("Change my address details", "edit_personal_details", True) is None
    assert mapped("Tomorrow?", "weather", False) is None
    assert mapped("Tomorrow?", "weather", True) == ("Tomorrow?", None)


def test_prioritize_test_and_reject_close_paraphrases():
    x = "please locate my shipment and provide a status update"
    rows = [
        (s, "label") for s in [x, x.upper() + "!", x + " now", "an unrelated topic"]
    ]
    assert unique(rows) == [0, 3]
    data = [(str(i), i % 2) for i in range(20)]
    a, b = stratify(data, 0.4)
    assert not set(a).intersection(b)
    assert len(a) == 12 and len(b) == 8
    assert (a, b) == tuple(stratify(data, 0.4))


def test_assets_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr("reliable_ai.ml.transfer_data.LAB", tmp_path)
    monkeypatch.setattr("reliable_ai.ml.transfer_data.LOCAL", {})
    (tmp_path / "train.csv").write_bytes(b"wrong")
    with pytest.raises(ValueError, match="Unexpected asset"):
        verify_inputs()
