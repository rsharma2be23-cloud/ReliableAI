"""Application factory and ASGI entry point for ReliableAI."""

from contextlib import asynccontextmanager
import logging
import json
import uuid
import time
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from reliable_ai.agent.config import AgentSettings
from reliable_ai.agent.provider import LLMProvider, build_provider
from reliable_ai.agent.service import AgentOrchestrator
from reliable_ai.api.routes.auth import router as auth_router
from reliable_ai.api.routes.agent import router as agent_router
from reliable_ai.api.routes.health import router as health_router
from reliable_ai.api.routes.prediction import router as prediction_router
from reliable_ai.api.services.model_service import ModelArtifactError, ModelService
from reliable_ai.api.settings import ApiSettings
from reliable_ai.api.operations import Metrics, RequestGuard
from reliable_ai.auth.config import AuthSettings
from reliable_ai.database.connection import DatabaseError, DemoDatabase, configured_database

logger = logging.getLogger(__name__)


def create_app(
    settings: ApiSettings | None = None,
    *,
    model_loader: Callable[[str | Path], Any] | None = None,
    agent_settings: AgentSettings | None = None,
    auth_settings: AuthSettings | None = None,
    provider_factory: Callable[[AgentSettings], LLMProvider] | None = None,
    database: DemoDatabase | None = None,
    expose_docs: bool = True,
) -> FastAPI:
    """Build the API and load its model once as the app enters its lifespan."""
    app_settings = settings or ApiSettings.from_environment()
    runtime_agent_settings = agent_settings or AgentSettings.from_environment()
    configured_auth_settings = auth_settings
    runtime_database = database or configured_database(
        timeout_seconds=min(runtime_agent_settings.request_timeout_seconds, 2.0),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        runtime_auth_settings = configured_auth_settings or AuthSettings.from_environment()
        app.state.auth_settings = runtime_auth_settings
        app.state.demo_database = runtime_database
        try:
            runtime_database.initialize()
        except DatabaseError as error:
            logger.error("Demo database is unavailable (%s)", type(error).__name__)
        service = ModelService(
            model_path=app_settings.model_path,
            metadata_path=app_settings.metadata_path,
            confidence_threshold=app_settings.confidence_threshold,
            model_loader=model_loader,
        )
        app.state.intent_model = service
        provider = (provider_factory or build_provider)(runtime_agent_settings)
        app.state.agent_service = AgentOrchestrator(
            provider=provider,
            database=runtime_database,
            settings=runtime_agent_settings,
        )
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
        description="Health, intent, authentication, and customer-support agent APIs.",
        version="0.2.0",
        lifespan=lifespan,
        openapi_url="/openapi.json" if expose_docs else None,
    )
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(prediction_router)
    app.include_router(agent_router)
    metrics = Metrics()
    app.get("/api/v1/metrics", tags=["operations"])(metrics.snapshot)
    app.add_middleware(RequestGuard, public=not expose_docs)

    @app.middleware("http")
    async def trace_request(request: Request, call_next):
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            if request.url.path.startswith("/api/"):
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            route = request.scope.get("route")
            event = {
                "event": "http_request", "request_id": request_id,
                "route": getattr(route, "path", "unmatched"), "status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                "agent": getattr(request.state, "agent_summary", None),
            }
            metrics.record(event, getattr(request.state, "prediction_fallback", None))
            logging.getLogger("uvicorn.error").info(json.dumps(event))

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
