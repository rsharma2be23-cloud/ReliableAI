"""Input and output contracts for customer-support intent predictions."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from reliable_ai.api.settings import MAX_TEXT_LENGTH

PredictionText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH),
]


class PredictionRequest(BaseModel):
    """Customer-support message to classify."""

    text: PredictionText = Field(
        description=f"Customer-support message (maximum {MAX_TEXT_LENGTH} characters)."
    )


class PredictionResponse(BaseModel):
    """Intent prediction with an explicit uncertainty/fallback signal."""

    predicted_intent: str
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_threshold: float = Field(ge=0.0, le=1.0)
    requires_fallback: bool
    model_version: str
