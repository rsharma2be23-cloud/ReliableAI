# Architecture

## Repository layout

- `backend/pyproject.toml` defines the installable Python project, runtime dependencies, development dependencies, and pytest settings.
- `backend/src/reliable_ai/main.py` creates the FastAPI application, loads the model during its lifespan, and registers routes.
- `backend/src/reliable_ai/api/routes/` contains HTTP route definitions for health/readiness and versioned intent prediction.
- `backend/src/reliable_ai/api/services/model_service.py` validates and loads the saved model plus metadata once at startup and serves predictions.
- `backend/src/reliable_ai/api/schemas/` defines request and response contracts.
- `backend/src/reliable_ai/ml/` contains dataset preparation and baseline training.
- `backend/src/reliable_ai/database/` manages SQLite schema, connections, transactions, and fictional demo seeding.
- `backend/src/reliable_ai/tools/` validates inputs and implements ownership-checked order lookup, refund eligibility, and simulated refund requests. These functions do not depend on HTTP routes or an LLM.
- Agent orchestration and policy checks remain future components; the deterministic tools are not called by an agent yet.
- `backend/tests/` contains backend tests.
- `frontend/` is a minimal Vite, React, and TypeScript application scaffold.
- `docs/` records project scope, architecture, and roadmap.

## API behavior

`GET /health` returns HTTP 200 with `{"status":"ok"}`. It only indicates that the process answered the request.

`GET /ready` returns HTTP 200 with `{"status":"ready","ready":true}` only after the model and its metadata load successfully. If they are missing or incompatible, it returns HTTP 503 with `{"status":"not_ready","ready":false}`. `/health` remains process health and does not depend on model readiness.

`POST /api/v1/predict` validates message length and whitespace, invokes the loaded scikit-learn Pipeline, and returns the predicted intent with its probability and fallback flag. See `docs/API.md` for the request and response contract.

The API does not train models. It loads local ignored model artifacts using paths from the environment or repository `models/` defaults. Requests with confidence below the configured threshold retain the model's prediction and set `requires_fallback` to true; a later component may decide how to handle that signal.

## SQLite support tools

`DemoDatabase` uses SQLite's standard library, a connection per operation, foreign-key enforcement, parameterized statements, and explicit transactions. The schema stores orders and simulated refunds. Refund rows have a unique order and idempotency key, and reference an order/customer pair together. Seed data uses fictional IDs and can be applied repeatedly without duplication. The default database path is the repository's ignored `data/reliable_ai_demo.sqlite3`; `RELIABLEAI_DATABASE_PATH` overrides it.

`lookup_order` only returns a matching order/customer pair; missing and unauthorized requests both produce `ORDER_NOT_FOUND`. `check_refund_eligibility` checks ownership, delivered status, the seeded eligibility flag, and existing refunds without mutation. `request_refund` repeats those checks inside an immediate transaction, creates a `simulated` record only when eligible, and returns an existing result on same-key retries. Reusing a key for another order/customer produces `IDEMPOTENCY_KEY_CONFLICT`. Database internals are reduced to stable `DATABASE_ERROR` results.

These functions are deterministic backend tools; no agent, external customer system, payment service, or real money movement is connected. Future agent orchestration and policy checks will be layered around these explicit tool interfaces. See the README for initialization and examples.
