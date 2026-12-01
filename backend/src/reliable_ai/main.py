"""Application factory and ASGI entry point for ReliableAI."""

from contextlib import asynccontextmanager
import logging
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from reliable_ai.api.routes.health import router as health_router
from reliable_ai.api.routes.prediction import router as prediction_router
from reliable_ai.api.services.model_service import ModelArtifactError, ModelService
from reliable_ai.api.settings import ApiSettings

logger = logging.getLogger(__name__)


def create_app(
    settings: ApiSettings | None = None,
    *,
    model_loader: Callable[[str | Path], Any] | None = None,
) -> FastAPI:
    """Build the API and load its model once as the app enters its lifespan."""
    app_settings = settings or ApiSettings.from_environment()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        service = ModelService(
            model_path=app_settings.model_path,
            metadata_path=app_settings.metadata_path,
            confidence_threshold=app_settings.confidence_threshold,
            model_loader=model_loader,
        )
        app.state.intent_model = service
        try:
            service.load()
        except ModelArtifactError as error:
            logger.error(
                "Intent model is unavailable; predictions are disabled (%s)",
                type(error).__name__,
            )
        yield

    app = FastAPI(
        title="ReliableAI API",
        description="Health checks and customer-support intent predictions.",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.include_router(health_router)
    app.include_router(prediction_router)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        """Return useful validation details without echoing submitted text."""
        del request
        details = [
            {
                "loc": item.get("loc", []),
                "msg": item.get("msg", "Invalid request"),
                "type": item.get("type", "value_error"),
            }
            for item in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": details})

    return app


app = create_app()
