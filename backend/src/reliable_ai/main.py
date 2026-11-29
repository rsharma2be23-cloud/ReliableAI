"""Application factory and ASGI entry point for ReliableAI."""

from fastapi import FastAPI

from reliable_ai.api.routes.health import router as health_router


def create_app() -> FastAPI:
    """Build the FastAPI application and register its routes."""
    app = FastAPI(
        title="ReliableAI API",
        description="Foundation for AI model serving and agent reliability.",
        version="0.1.0",
    )
    app.include_router(health_router)
    return app


app = create_app()
