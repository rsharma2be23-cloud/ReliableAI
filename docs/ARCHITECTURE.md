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
- `backend/src/reliable_ai/agent/` defines the provider interface, deterministic fake provider, OpenAI-compatible provider, strict agent contracts, and bounded orchestration. `backend/src/reliable_ai/api/routes/agent.py` exposes the chat route.
- `backend/src/reliable_ai/evaluation/` validates the versioned trajectory benchmark, runs each task with an isolated local database and deterministic provider, normalizes trajectories, computes metrics, and writes local reports.
- `backend/tests/` contains backend tests.
- `frontend/` is a Vite, React, and TypeScript support demo. `src/api/agent.ts` owns the chat request, response validation, timeout, and safe error messages; `src/components/` renders the run summary and redacted activity trace.
- `docs/` records project scope, architecture, and roadmap.

## API behavior

`GET /health` returns HTTP 200 with `{"status":"ok"}`. It only indicates that the process answered the request.

`GET /ready` returns HTTP 200 with `{"status":"ready","ready":true}` only after the model and its metadata load successfully. If they are missing or incompatible, it returns HTTP 503 with `{"status":"not_ready","ready":false}`. `/health` remains process health and does not depend on model readiness.

`POST /api/v1/predict` validates message length and whitespace, invokes the loaded scikit-learn Pipeline, and returns the predicted intent with its probability and fallback flag. See `docs/API.md` for the request and response contract.

The API does not train models. It loads local ignored model artifacts using paths from the environment or repository `models/` defaults. Requests with confidence below the configured threshold retain the model's prediction and set `requires_fallback` to true; a later component may decide how to handle that signal.

## SQLite support tools

`DemoDatabase` uses SQLite's standard library, a connection per operation, foreign-key enforcement, parameterized statements, and explicit transactions. The schema stores orders and simulated refunds. Refund rows have a unique order and idempotency key, and reference an order/customer pair together. Seed data uses fictional IDs and can be applied repeatedly without duplication. The default database path is the repository's ignored `data/reliable_ai_demo.sqlite3`; `RELIABLEAI_DATABASE_PATH` overrides it.

`lookup_order` only returns a matching order/customer pair; missing and unauthorized requests both produce `ORDER_NOT_FOUND`. `check_refund_eligibility` checks ownership, delivered status, the seeded eligibility flag, and existing refunds without mutation. `request_refund` repeats those checks inside an immediate transaction, creates a `simulated` record only when eligible, and returns an existing result on same-key retries. Reusing a key for another order/customer produces `IDEMPOTENCY_KEY_CONFLICT`. Database internals are reduced to stable `DATABASE_ERROR` results.

These functions are deterministic backend tools; no external customer system, payment service, or real money movement is connected. See the README for initialization and examples.

## Agent workflow and provider boundary

`POST /api/v1/agent/chat` validates the message and demo customer ID, invokes the already-loaded intent classifier, and passes the predicted intent and confidence to the provider as context. The provider can return a direct response or one structured call to an allowed tool. The orchestration layer rejects unknown tools and malformed/extra arguments, validates order IDs, and supplies customer identity and the request idempotency key itself. Tool execution delegates only to the Phase 4 functions; the LLM never receives database, SQL, shell, or URL access.

The provider interface is asynchronous. `FakeProvider` is a deterministic local test/development double and is selected when no usable key is configured. `OpenAICompatibleProvider` uses structured chat-completion tool calls; provider name, model, base URL, and limits are configured through environment variables. `OPENAI_API_KEY` is read from the environment only. Provider errors, rate limits, malformed replies, and timeouts produce safe termination codes without returning internal details.

Agent execution is limited by `RELIABLEAI_AGENT_MAX_STEPS`, `RELIABLEAI_AGENT_MAX_TOOL_CALLS`, and `RELIABLEAI_AGENT_TIMEOUT_SECONDS`. Repeated identical tool name/argument pairs are detected before a second execution. The response trace is ordered by provider step and includes `step_number`, `tool_name`, redacted `validated_arguments`, `tool_result_status`, `duration_ms`, and `termination_reason`; messages and identifier values are not logged or returned in the trace.

Tool-backed final messages are rendered from typed tool results, not provider prose. Thus order details and refund outcomes stay grounded in database results, and a failed refund result cannot be turned into a success claim. Refund records and all related statements remain simulated. The request's `customer_id` is demo context and is not authenticated; a deployed service must derive it from a verified identity. See the README for setup and request examples.

## Frontend agent integration

The frontend posts the backend's exact chat request fields (`text`, `customer_id`, and a generated `idempotency_key`) to `/api/v1/agent/chat` and validates the documented response and trace fields before rendering. In local development, Vite proxies `/api`, `/health`, and `/ready` to `RELIABLEAI_BACKEND_PROXY_URL` (default `http://127.0.0.1:8000`). `VITE_RELIABLEAI_API_BASE_URL` optionally selects a direct API base URL; it is public configuration and must never contain a secret. A direct cross-origin backend must separately allow the frontend origin.

The chat provides fictional demo-customer context only. It does not authenticate a customer. Tool trace views show step number, tool name, safe status label, duration, and termination reason while hiding argument values. The compact summary shows intent, confidence, step/tool counts, and stop reason. Refund success UI is enabled only by a `request_refund` trace status of `REFUND_CREATED` or `IDEMPOTENT_REPLAY`; every success is labeled simulated. Failed or unavailable responses display a generic safe message and never reveal backend details. The interface is a demo and does not connect to real customers, orders, or payment processing.

## Trajectory evaluation

The benchmark at `backend/src/reliable_ai/evaluation/benchmarks/agent_trajectories_v1.json` is versioned `1.0.0` and contains 50 fictional tasks. Cases cover lookup, refund decisions and outcomes, authorization/missing data, direct and ambiguous messages, low-confidence classifier context, provider/tool failures, loop detection, and execution limits. Each task runs against a fresh seeded temporary SQLite file, so state-changing refund tasks cannot influence later tasks.

The runner calls the existing `AgentOrchestrator` and reuses its ordered trace. The API trace keeps identifiers redacted; the evaluator joins internally captured deterministic fake-provider arguments for scoring and emits only redacted argument values in reports. It injects fixed classifier context, including low-confidence fixtures, so this benchmark evaluates agent trajectories rather than model quality.

Metrics are fractions from 0 to 1. Task success requires the expected sequence, argument constraints, termination reason, and semantic tool outcome to match. Sequence accuracy compares ordered tool selections; selection accuracy is positional and penalizes missing/extra calls. Argument accuracy checks task-defined constraints and penalizes missing/extra calls. Unnecessary-call rate measures selected calls that exceed or differ from expectation; direct no-tool tasks have zero unnecessary calls. Termination accuracy compares the declared stop reason. Category and failure-reason counts identify trajectory mismatches. Per-category values are macro averages across tasks in that category.

Run `reliable-ai-evaluate-agent` from `backend/`; reports are written under the ignored root `reports/agent_evaluation/`. Each JSON/Markdown report records benchmark version, timestamp, task count, overall/category metrics, and redacted failure summaries. Add tasks using unique `RAT-NNN` IDs and existing schemas; use only fictional context and specify sequence, argument constraints, termination reason, and outcome. Extend the category/behavior enums and deterministic runner only for new scenario types.

The data and provider are synthetic and deliberately deterministic. The scores establish repeatable regression checks, not expected production performance. The fake provider is rule-based, and the runner does not call a live LLM or score the classifier's predictions.
