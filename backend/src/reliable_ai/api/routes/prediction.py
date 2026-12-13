"""Versioned customer-support intent prediction endpoint."""

import logging

from fastapi import APIRouter, HTTPException, Request

from reliable_ai.api.schemas.prediction import PredictionRequest, PredictionResponse
from reliable_ai.api.services.model_service import ModelUnavailableError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["predictions"])


@router.post("/predict", response_model=PredictionResponse)
def predict_intent(
    body: PredictionRequest,
    request: Request,
) -> PredictionResponse:
    """Classify a message; input text is never logged by this handler."""
    service = getattr(request.app.state, "intent_model", None)
    if service is None or not service.is_loaded:
        raise HTTPException(status_code=503, detail="Intent prediction model is unavailable")

    try:
        result = PredictionResponse(**service.predict(body.text))
        request.state.prediction_fallback = result.requires_fallback
        return result
    except ModelUnavailableError:
        raise HTTPException(status_code=503, detail="Intent prediction model is unavailable") from None
    except Exception as error:
        logger.error("Intent prediction failed (%s)", type(error).__name__)
        raise HTTPException(status_code=500, detail="Prediction could not be completed") from None
