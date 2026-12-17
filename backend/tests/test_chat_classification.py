"""Chat can reuse ML features without reusing any decision or customer state."""

from fastapi.testclient import TestClient
import pytest
from test_inference_api import make_app


def test_cache_is_scoped_bounded_and_expires(tmp_path, monkeypatch):
    app, fixture, _ = make_app(tmp_path)
    with TestClient(app):
        service = app.state.intent_model
        now = [1.0]
        monkeypatch.setattr(
            "reliable_ai.api.services.model_service.monotonic", lambda: now[0]
        )
        text = "private order question"
        first = service.predict_for_chat(text, "owner-a")
        first["confidence"] = 0
        assert service.predict_for_chat(text, "owner-a")["confidence"] == 0.9
        service.predict_for_chat(text, "owner-b")
        assert fixture.received_texts == [text] * 2
        now[0] += 61
        service.predict_for_chat(text, "owner-a")
        assert fixture.received_texts == [text] * 3
        assert text not in repr(service._recent) and "owner-a" not in repr(
            service._recent
        )
        for i in range(129):
            service.predict_for_chat(str(i), "owner-a")
        assert len(service._recent) == 128
        service.predict_for_chat(text, "owner-a")
        assert fixture.received_texts.count(text) == 4


def test_errors_not_reused(tmp_path):
    app, fixture, _ = make_app(tmp_path, probabilities=(0.1, float("nan")))
    with TestClient(app):
        service = app.state.intent_model
        with pytest.raises(ValueError):
            service.predict_for_chat("test", "owner")
        fixture.probabilities = (0.1, 0.9)
        assert service.predict_for_chat("test", "owner")["confidence"] == 0.9
        assert fixture.received_texts == ["test", "test"]
