# Architecture

## Repository layout

- `backend/pyproject.toml` defines the installable Python project, runtime dependencies, development dependencies, and pytest settings.
- `backend/src/reliable_ai/main.py` creates the FastAPI application and registers routers.
- `backend/src/reliable_ai/api/routes/` contains HTTP route definitions. The initial health router defines `/health` and `/ready`.
- `ml/`, `agent/`, `tools/`, `policies/`, `evaluation/`, and `database/` are package boundaries reserved for later phases.
- `backend/tests/` contains backend tests.
- `frontend/` is a minimal Vite, React, and TypeScript application scaffold.
- `docs/` records project scope, architecture, and roadmap.

## Initial API behavior

`GET /health` returns HTTP 200 with `{"status":"ok"}`. It only indicates that the process answered the request.

`GET /ready` returns HTTP 200 with `{"status":"ready","ready":true}`. In Phase 1 there are no external services or initialization dependencies to check, so readiness is unconditional. Add dependency checks when real dependencies are introduced; this endpoint currently does not prove model or database availability.

## Intended future request flow

A frontend request will reach the API layer. Intent classification will be handled by the ML component. Requests requiring an action may be passed to a controlled agent, which can invoke only approved tools under policy checks. Persistence will be provided by the database component. Evaluation will measure model and agent behavior independently and across workflows.

This is a target architecture, not implemented behavior. Phase 1 deliberately adds no orchestration abstractions or business logic.
