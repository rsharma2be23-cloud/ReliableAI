"""Health and readiness endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["status"])


class StatusResponse(BaseModel):
    """Simple status payload returned by the process status routes."""

    status: str
    ready: bool | None = None


@router.get("/health", response_model=StatusResponse, response_model_exclude_none=True)
def health() -> StatusResponse:
    """Confirm that the API process can respond to requests."""
    return StatusResponse(status="ok")


@router.get("/ready", response_model=StatusResponse)
def readiness() -> StatusResponse:
    """Report initial readiness; no dependencies require checks in Phase 1."""
    return StatusResponse(status="ready", ready=True)
