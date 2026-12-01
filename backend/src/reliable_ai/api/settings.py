"""Environment-backed API configuration with safe, explicit defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MODEL_PATH = PROJECT_ROOT / "models" / "intent_classifier.joblib"
DEFAULT_METADATA_PATH = PROJECT_ROOT / "models" / "metadata.json"
DEFAULT_CONFIDENCE_THRESHOLD = 0.65
MAX_TEXT_LENGTH = 2000


@dataclass(frozen=True)
class ApiSettings:
    """Configuration used by the inference API."""

    model_path: Path = DEFAULT_MODEL_PATH
    metadata_path: Path = DEFAULT_METADATA_PATH
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0 and 1")

    @classmethod
    def from_environment(cls) -> "ApiSettings":
        """Read optional local model paths and confidence threshold."""
        raw_threshold = os.getenv(
            "RELIABLEAI_CONFIDENCE_THRESHOLD",
            str(DEFAULT_CONFIDENCE_THRESHOLD),
        )
        try:
            threshold = float(raw_threshold)
        except ValueError as error:
            raise ValueError("RELIABLEAI_CONFIDENCE_THRESHOLD must be a number from 0 to 1") from error

        return cls(
            model_path=Path(os.getenv("RELIABLEAI_MODEL_PATH", str(DEFAULT_MODEL_PATH))),
            metadata_path=Path(
                os.getenv("RELIABLEAI_MODEL_METADATA_PATH", str(DEFAULT_METADATA_PATH))
            ),
            confidence_threshold=threshold,
        )
