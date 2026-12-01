# Architecture

## Repository layout

- `backend/pyproject.toml` defines the installable Python project, runtime dependencies, development dependencies, and pytest settings.
- `backend/src/reliable_ai/main.py` creates the FastAPI application, loads the model during its lifespan, and registers routes.
- `backend/src/reliable_ai/api/routes/` contains HTTP route definitions for health/readiness and versioned intent prediction.
- `backend/src/reliable_ai/api/services/model_service.py` validates and loads the saved model plus metadata once at startup and serves predictions.
- `backend/src/reliable_ai/api/schemas/` defines request and response contracts.
- `ml/` contains dataset preparation and baseline training. `agent/`, `tools/`, `policies/`, `evaluation/`, and `database/` remain future components.
- `backend/tests/` contains backend tests.
- `frontend/` is a minimal Vite, React, and TypeScript application scaffold.
- `docs/` records project scope, architecture, and roadmap.

## API behavior

`GET /health` returns HTTP 200 with `{"status":"ok"}`. It only indicates that the process answered the request.

`GET /ready` returns HTTP 200 with `{"status":"ready","ready":true}` only after the model and its metadata load successfully. If they are missing or incompatible, it returns HTTP 503 with `{"status":"not_ready","ready":false}`. `/health` remains process health and does not depend on model readiness.

`POST /api/v1/predict` validates message length and whitespace, invokes the loaded scikit-learn Pipeline, and returns the predicted intent with its probability and fallback flag. See `docs/API.md` for the request and response contract.

The API does not train models. It loads local ignored model artifacts using paths from the environment or repository `models/` defaults. Requests with confidence below the configured threshold retain the model's prediction and set `requires_fallback` to true; a later component may decide how to handle that signal.

## Future request flow

Requests that require business actions may later be passed to a controlled agent, which can invoke only approved tools under policy checks. Persistence will be provided by the database component. Those components are not implemented in Phase 3.
