"""Safe loading and inference wrapper for the serialized intent model."""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import secrets
from threading import Lock
from time import monotonic
import json
import math
from pathlib import Path
from typing import Any, Callable

import joblib


class ModelArtifactError(RuntimeError):
    """Raised when the local model or metadata cannot be used safely."""


class ModelUnavailableError(RuntimeError):
    """Raised when prediction is requested before a model is loaded."""


class ModelService:
    """Loads one model at startup and reuses it for every prediction request."""

    def __init__(
        self,
        *,
        model_path: Path,
        metadata_path: Path,
        confidence_threshold: float,
        model_loader: Callable[[str | Path], Any] | None = None,
    ) -> None:
        self.model_path = model_path
        self.metadata_path = metadata_path
        self.confidence_threshold = confidence_threshold
        self.model_loader = model_loader or joblib.load
        self._model: Any | None = None
        self._intent_to_label: dict[str, int] = {}
        self._model_version: str | None = None
        self._classes: tuple[str, ...] = ()
        self._salt = secrets.token_bytes(32)
        self._lock = Lock()
        self._recent: OrderedDict[bytes, tuple[float, dict]] = OrderedDict()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        """Load and validate artifact plus metadata; safe to call once at startup."""
        if self.is_loaded:
            return
        if not self.model_path.is_file() or not self.metadata_path.is_file():
            raise ModelArtifactError("Model artifact or metadata is missing")

        try:
            model = self.model_loader(self.model_path)
            metadata = json.loads(self.metadata_path.read_text(encoding="utf-8"))
            mapping = metadata["class_mapping"]
            intent_to_label_raw = mapping["intent_to_label"]
            label_to_intent_raw = mapping["label_to_intent"]
            if not isinstance(intent_to_label_raw, dict) or not isinstance(label_to_intent_raw, dict):
                raise ValueError("Class mapping is not an object")
            intent_to_label = {
                str(intent): int(label) for intent, label in intent_to_label_raw.items()
            }
            label_to_intent = {
                str(label): str(intent) for label, intent in label_to_intent_raw.items()
            }
            if not intent_to_label or {
                str(label): intent for intent, label in intent_to_label.items()
            } != label_to_intent:
                raise ValueError("Class mappings are incomplete or inconsistent")

            classes = getattr(model, "classes_", None)
            if classes is None or not callable(getattr(model, "predict", None)):
                raise ValueError("Model does not expose prediction classes")
            if not callable(getattr(model, "predict_proba", None)):
                raise ValueError("Model does not expose prediction probabilities")
            labels = tuple(str(item) for item in classes)
            if len(labels) != len(intent_to_label) or set(labels) != set(intent_to_label):
                raise ValueError("Model classes do not match metadata")

            metadata_version = metadata.get("model_version")
            if isinstance(metadata_version, str) and metadata_version.strip():
                version = metadata_version.strip()
            else:
                version = hashlib.sha256(self.model_path.read_bytes()).hexdigest()[:16]
        except Exception as error:
            if isinstance(error, ModelArtifactError):
                raise
            raise ModelArtifactError("Model artifact or metadata is incompatible") from error

        self._classes = labels
        self._model = model
        self._intent_to_label = intent_to_label
        self._model_version = version

    def predict_for_chat(self, text: str, customer_id: str) -> dict[str, str | float | bool]:
        """Reuse only short-lived classification output within one verified identity."""
        # This lifespan owns one immutable model. Retain no input or identifier.
        digest = hashlib.blake2b(key=self._salt)
        digest.update(json.dumps([customer_id, self.confidence_threshold, text]).encode())
        key = digest.digest()
        with self._lock:
            hit = self._recent.get(key)
            if hit and hit[0] > monotonic():
                self._recent.move_to_end(key)
                return hit[1].copy()
        # Never hold the lock over inference, or retain a failed prediction.
        result = self.predict(text)
        with self._lock:
            self._recent[key] = (monotonic() + 60, result.copy())
            self._recent.move_to_end(key)
            if len(self._recent) > 128:
                self._recent.popitem(last=False)
        return result

    def predict(self, text: str) -> dict[str, str | float | bool]:
        """Predict an intent and its probability without inventing a fallback label."""
        model = self._model
        if model is None or self._model_version is None:
            raise ModelUnavailableError("Intent model is not loaded")

        # The trained logistic and dummy classifiers both choose the largest probability.
        probabilities = model.predict_proba([text])[0]
        classes = self._classes
        if len(probabilities) != len(classes) or not all(0 <= p <= 1 for p in probabilities):
            raise ValueError("Model returned an inconsistent prediction")
        best = max(range(len(classes)), key=probabilities.__getitem__)
        predicted_intent = classes[best]
        confidence = float(probabilities[best])
        if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
            raise ValueError("Model returned an invalid confidence")

        return {
            "predicted_intent": predicted_intent,
            "confidence": confidence,
            "confidence_threshold": self.confidence_threshold,
            "requires_fallback": confidence < self.confidence_threshold,
            "model_version": self._model_version,
        }
