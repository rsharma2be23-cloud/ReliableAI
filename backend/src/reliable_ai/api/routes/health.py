"""Health and readiness endpoints."""

from fastapi import APIRouter, Request
from pydantic import BaseModel
from fastapi.responses import JSONResponse

router = APIRouter(tags=["status"])


class StatusResponse(BaseModel):
    """Simple status payload returned by the process status routes."""

    status: str
    ready: bool | None = None


@router.get("/health", response_model=StatusResponse, response_model_exclude_none=True)
def health() -> StatusResponse:
    """Confirm that the API process can respond to requests."""
    return StatusResponse(status="ok")


@router.get("/ready", response_model=StatusResponse, responses={503: {"model": StatusResponse}})
def readiness(request: Request) -> StatusResponse | JSONResponse:
    """Report readiness only when the intent model is loaded and validated."""
    service = getattr(request.app.state, "intent_model", None)
    if service is None or not service.is_loaded:
        return JSONResponse(
            status_code=503,
            content=StatusResponse(status="not_ready", ready=False).model_dump(),
        )
    return StatusResponse(status="ready", ready=True)
