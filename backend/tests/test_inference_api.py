import json

import pytest
from fastapi.testclient import TestClient

from reliable_ai.api.settings import ApiSettings
from reliable_ai.auth.config import AuthSettings
from reliable_ai.main import create_app


class FixtureModel:
    classes_ = ["billing", "track_order"]

    def __init__(self, probabilities=(0.1, 0.9)):
        self.probabilities = probabilities
        self.received_texts = []

    def predict(self, texts):
        self.received_texts.extend(texts)
        return [self.classes_[self.probabilities.index(max(self.probabilities))]]

    def predict_proba(self, texts):
        self.received_texts.extend(texts)
        return [self.probabilities]


def make_app(tmp_path, *, probabilities=(0.1, 0.9), loader=None, artifacts_exist=True):
    tmp_path.mkdir(parents=True, exist_ok=True)
    model_path = tmp_path / "intent.joblib"
    metadata_path = tmp_path / "metadata.json"
    if artifacts_exist:
        model_path.write_bytes(b"fixture model artifact")
        metadata_path.write_text(
            json.dumps(
                {
                    "class_mapping": {
                        "intent_to_label": {"billing": 0, "track_order": 1},
                        "label_to_intent": {"0": "billing", "1": "track_order"},
                    }
                }
            ),
            encoding="utf-8",
        )

    fixture_model = FixtureModel(probabilities)
    load_calls = []

    def load_model(path):
        load_calls.append(path)
        if loader is not None:
            return loader(path)
        return fixture_model

    settings = ApiSettings(
        model_path=model_path,
        metadata_path=metadata_path,
        confidence_threshold=0.65,
    )
    return create_app(
        settings,
        model_loader=load_model,
        auth_settings=AuthSettings(signing_secret="inference-test-signing-secret-long"),
    ), fixture_model, load_calls


def test_duplicate_probability_labels_fail_readiness(tmp_path):
    app, model, _ = make_app(tmp_path)
    model.classes_ = ["billing", "track_order", "track_order"]
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 503


def test_valid_prediction_uses_model_probability_and_loads_once(tmp_path):
    app, model, load_calls = make_app(tmp_path)

    with TestClient(app) as client:
        response = client.post("/api/v1/predict", json={"text": "Where is my order?"})
        second_response = client.post("/api/v1/predict", json={"text": "Track a shipment"})
        readiness = client.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["predicted_intent"] == "track_order"
    assert body["confidence"] == pytest.approx(0.9)
    assert body["confidence_threshold"] == 0.65
    assert body["requires_fallback"] is False
    assert body["model_version"]
    assert set(body) == {
        "predicted_intent",
        "confidence",
        "confidence_threshold",
        "requires_fallback",
        "model_version",
    }
    assert second_response.status_code == 200
    assert readiness.status_code == 200
    assert readiness.json() == {"status": "ready", "ready": True}
    assert len(load_calls) == 1
    assert model.received_texts == ["Where is my order?", "Track a shipment"]


def test_threshold_and_model_paths_can_be_configured_from_environment(monkeypatch, tmp_path):
    model_path = tmp_path / "custom-model.joblib"
    metadata_path = tmp_path / "custom-metadata.json"
    monkeypatch.setenv("RELIABLEAI_MODEL_PATH", str(model_path))
    monkeypatch.setenv("RELIABLEAI_MODEL_METADATA_PATH", str(metadata_path))
    monkeypatch.setenv("RELIABLEAI_CONFIDENCE_THRESHOLD", "0.8")

    settings = ApiSettings.from_environment()

    assert settings.model_path == model_path
    assert settings.metadata_path == metadata_path
    assert settings.confidence_threshold == 0.8


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_empty_or_whitespace_input_returns_sanitized_422(tmp_path, text):
    app, _, _ = make_app(tmp_path)

    with TestClient(app) as client:
        response = client.post("/api/v1/predict", json={"text": text})

    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]
    if text:
        assert text not in response.text


def test_excessively_long_input_returns_422_without_echoing_message(tmp_path):
    app, _, _ = make_app(tmp_path)
    text = "x" * 2001

    with TestClient(app) as client:
        response = client.post("/api/v1/predict", json={"text": text})

    assert response.status_code == 422
    assert text not in response.text


def test_confidence_below_threshold_requires_fallback_without_changing_intent(tmp_path):
    app, _, _ = make_app(tmp_path, probabilities=(0.49, 0.51))

    with TestClient(app) as client:
        response = client.post("/api/v1/predict", json={"text": "some request"})

    assert response.status_code == 200
    assert response.json()["predicted_intent"] == "track_order"
    assert response.json()["confidence"] == pytest.approx(0.51)
    assert response.json()["requires_fallback"] is True


def test_confidence_above_threshold_does_not_require_fallback(tmp_path):
    app, _, _ = make_app(tmp_path, probabilities=(0.9, 0.1))

    with TestClient(app) as client:
        response = client.post("/api/v1/predict", json={"text": "billing question"})

    assert response.status_code == 200
    assert response.json()["predicted_intent"] == "billing"
    assert response.json()["confidence"] == pytest.approx(0.9)
    assert response.json()["requires_fallback"] is False


def test_model_not_loaded_returns_503_and_health_remains_available(tmp_path):
    app, _, _ = make_app(tmp_path)

    # Requests without a lifespan context exercise a process before startup.
    client = TestClient(app)
    response = client.post("/api/v1/predict", json={"text": "track my order"})
    health = client.get("/health")
    ready = client.get("/ready")
    client.close()

    assert response.status_code == 503
    assert response.json() == {"detail": "Intent prediction model is unavailable"}
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "ready": False}


def test_artifact_load_failure_is_safe_and_readiness_is_false(tmp_path):
    def fail_loading(_path):
        raise RuntimeError("private path and loader details")

    app, _, _ = make_app(tmp_path, loader=fail_loading)

    with TestClient(app) as client:
        health = client.get("/health")
        ready = client.get("/ready")
        prediction = client.post("/api/v1/predict", json={"text": "track an order"})

    assert health.status_code == 200
    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "ready": False}
    assert prediction.status_code == 503
    assert "private path" not in prediction.text
    assert "RuntimeError" not in prediction.text


def test_missing_artifacts_do_not_attempt_loading_or_expose_paths(tmp_path):
    app, _, load_calls = make_app(tmp_path, artifacts_exist=False)

    with TestClient(app) as client:
        ready = client.get("/ready")
        prediction = client.post("/api/v1/predict", json={"text": "track my order"})

    assert load_calls == []
    assert ready.status_code == 503
    assert prediction.status_code == 503
    assert str(tmp_path) not in prediction.text
