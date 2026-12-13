"""Health and readiness endpoints."""

from fastapi import APIRouter, Request
from pydantic import BaseModel
from fastapi.responses import JSONResponse
from reliable_ai.database.connection import DatabaseError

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
    """Require a validated model and a readable order store."""
    service = getattr(request.app.state, "intent_model", None)
    database = getattr(request.app.state, "demo_database", None)
    ready = service is not None and service.is_loaded and database is not None
    if ready:
        try:
            with database.transaction() as connection:
                connection.execute("SELECT order_id FROM orders LIMIT 1").fetchone()
        except DatabaseError:
            ready = False
    if not ready:
        return JSONResponse(
            status_code=503,
            content=StatusResponse(status="not_ready", ready=False).model_dump(),
        )
    return StatusResponse(status="ready", ready=True)
