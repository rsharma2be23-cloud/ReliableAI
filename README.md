# ReliableAI

ReliableAI is an engineering project for reliable AI-assisted customer support: intent classification, controlled support tools, and measurable reliability. Phases 1–5 established the monorepo, model baseline/API, local SQLite tools, and bounded agent orchestration. Phase 6 adds a deterministic trajectory-evaluation framework. This remains a research/demo project, not a production system.

## Architecture

- `backend/`: installable Python package using FastAPI and Pydantic. The ML package prepares and serves the intent baseline; the database and tools packages provide local SQLite order lookup, refund eligibility, and simulated refunds.
- `backend/src/reliable_ai/agent/`: provider boundary and bounded orchestration that can call only the three existing support tools.
- `backend/src/reliable_ai/evaluation/`: versioned synthetic benchmark, trajectory normalization, metrics, and offline report runner.
- `frontend/`: React + TypeScript + Vite customer-support demo with a centralized agent API client, chat, safe run summary, and redacted tool trace.
- `docs/`: scope, architecture, dataset attribution and methodology, and phased roadmap.

## Prerequisites

Python 3.11 or newer and Node.js 20 or newer with npm. The project was verified with Python 3.12.4.

## Run the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
uvicorn reliable_ai.main:app --reload --env-file ../.env
```

Before starting the API, ensure the Phase 2 model and metadata exist under `models/`. If needed, run `reliable-ai-download-data`, `reliable-ai-prepare-data --seed 42`, and `reliable-ai-train --seed 42` from `backend/`. The API loads and validates the saved model once during startup; it does not train during startup. Copy `.env.example` to the untracked `.env` and set `RELIABLEAI_MODEL_PATH`, `RELIABLEAI_MODEL_METADATA_PATH`, or `RELIABLEAI_CONFIDENCE_THRESHOLD` to override defaults. Uvicorn reads these settings using the `--env-file ../.env` option. The default confidence threshold is `0.65`.

Authentication requires a private signing secret. Generate one locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and put the output in `RELIABLEAI_AUTH_SECRET` in the untracked root `.env`. Do not publish it. `RELIABLEAI_AUTH_TOKEN_EXPIRE_MINUTES` defaults to 30 (allowed range: 1–1440). The application refuses to start with a missing or shorter-than-32-byte secret.

The API listens at `http://127.0.0.1:8000`. `GET /health` reports process health. `GET /ready` returns 200 only after the model loads; it returns 503 with `{"status":"not_ready","ready":false}` when the model or metadata is missing or incompatible. Interactive API docs are at `/docs`.

## Local order and refund tools

The deterministic support tools use a local SQLite database. From `backend/`, create and seed it with fictional records (safe to repeat):

```powershell
python -m reliable_ai.database.seed
# or, after installing the package, reliable-ai-seed-demo
```

The default file is `data/reliable_ai_demo.sqlite3` at the repository root; set `RELIABLEAI_DATABASE_PATH` to override it. Database files are ignored by Git. Seed records cover eligible, already-refunded, cancelled, non-eligible, and other-customer orders.

Seed the two fictional authentication users from `backend/` after copying `.env.example` (user seeding itself does not need the signing secret):

```powershell
python -m reliable_ai.auth.seed
# or: reliable-ai-seed-auth
```

This repeatable command stores Argon2 password hashes in the ignored SQLite database and does not replace existing credentials. Local-only demo credentials are `demo-alpha` / `AlphaDemo-2026!` (customer `CUST-DEMO-ALPHA`) and `demo-beta` / `BetaDemo-2026!` (customer `CUST-DEMO-BETA`). These public demo passwords are not suitable for any real account.

Tool functions live in `reliable_ai.tools.order_tools` and accept validated Pydantic inputs. For example:

```python
from reliable_ai.database.connection import DemoDatabase, default_database_path
from reliable_ai.tools.order_tools import lookup_order, request_refund
from reliable_ai.tools.schemas import OrderLookupInput, RefundRequestInput

db = DemoDatabase(default_database_path())
order = lookup_order(
    OrderLookupInput(order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-ALPHA"), db
)
refund = request_refund(
    RefundRequestInput(
        order_id="ORD-DEMO-1001",
        customer_id="CUST-DEMO-ALPHA",
        idempotency_key="demo-request-1001",
    ), db
)
```

`check_refund_eligibility` reports a reason code without changing data. Each tool checks the order/customer pair itself, and missing and unauthorized lookups return the same `ORDER_NOT_FOUND` result. Refund creation is a **local simulation only**; it does not contact a payment processor or transfer money. Repeating a request with the same key and same order returns the original simulated refund; reusing that key for another order/customer returns `IDEMPOTENCY_KEY_CONFLICT`.

### Predict an intent

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/predict `
  -ContentType 'application/json' `
  -Body '{"text":"Where is my order?"}'
```

The response includes `predicted_intent`, `confidence`, `confidence_threshold`, `requires_fallback`, and `model_version`. If confidence is below the threshold, `requires_fallback` is true; the API does not substitute another intent. Invalid text receives HTTP 422, and requests over 2,000 characters are rejected. See [docs/API.md](docs/API.md) for the full contract.

## Run the backend tests

From `backend/` with the virtual environment active:

```powershell
pytest
```

## Prepare and train the Phase 2 baseline

From `backend/` with the virtual environment active:

```powershell
reliable-ai-download-data
reliable-ai-prepare-data --seed 42
reliable-ai-train --seed 42
```

The downloader saves the official CSV under `data/raw/` and verifies its pinned source revision and Git blob hash. Preparation writes stratified CSV splits, stable class mappings, and a row-count report under `data/processed/`. Training saves the selected scikit-learn Pipeline and its metadata/metrics under `models/`. These dataset and model artifacts are ignored by Git. See [docs/DATASET.md](docs/DATASET.md) for attribution, methodology, and measured baseline results.

## Run the frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Vite prints the local development URL. By default its development proxy forwards `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000`. Copy `frontend/.env.example` to `frontend/.env.local` to configure it. Set `RELIABLEAI_BACKEND_PROXY_URL` if FastAPI listens elsewhere, or set `VITE_RELIABLEAI_API_BASE_URL` to use an explicit backend base URL. Vite variables are public build-time configuration; do not put secrets in them. Build with `npm run build` and run the offline frontend suite with `npm test` from `frontend/`.

Sign in with one of the demo accounts above. The frontend stores the access token in `sessionStorage` for the current browser tab, verifies the saved profile on reload, and sends the token in the `Authorization: Bearer` header. Logout clears the tab's token. Browser storage is accessible to JavaScript running on the page, so this is a local demo convenience rather than a production token-storage design. Example prompts cover order lookup, refund eligibility, and simulated refunds. Sign in as Alpha to look up or request a simulated refund for `ORD-DEMO-1001`; sign in as Beta and try the same order to see the backend deny access. All refunds are local simulated records; no real payment is made.

The backend derives customer identity from the verified, expiring JWT and current seeded user record. The agent request schema has no `customer_id` field; an extra client-supplied identity is rejected, and tool arguments containing identity are rejected by the existing strict schema. `/api/v1/auth/me` returns only the safe profile for the bearer token. This demo does not include registration, account recovery, rate limiting, revocation lists, or real customer authentication. Do not connect it to real customer or payment data.

## Configuration

Copy `.env.example` to `.env` when local configuration is needed. It contains placeholders only; do not commit secrets.

## Agent chat

Before using the fake provider with order tools, seed the local demo database from `backend/`:

```powershell
python -m reliable_ai.database.seed
```

With no provider API key, the API selects the deterministic fake provider. It is a local test/development double, not a real language model. Start the API as above, then send:

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/demo-login `
  -ContentType 'application/json' `
  -Body '{"username":"demo-alpha","password":"AlphaDemo-2026!"}'
$headers = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/chat `
  -Headers $headers -ContentType 'application/json' `
  -Body '{"text":"What is the status of ORD-DEMO-1001?"}'
Invoke-RestMethod -Method Get -Uri http://127.0.0.1:8000/api/v1/auth/me -Headers $headers
```

The response includes `assistant_message`, classifier intent/confidence, `agent_steps`, `tool_calls`, `termination_reason`, and an ordered `execution_trace`. Trace entries contain step number, tool name, redacted validated arguments, result status, duration in milliseconds, and termination reason. Message text, customer IDs, order IDs, idempotency keys, and API keys are not included in traces or logged by default.

The only allowed tools are `lookup_order`, `check_refund_eligibility`, and `request_refund`. The application supplies customer identity from the verified token and a request idempotency key; model-provided customer IDs and extra arguments are rejected. Each existing tool independently enforces ownership and refund rules. Refund responses are generated from tool results and always state that the record is simulated; no real payment occurs.

Agent limits can be configured with `RELIABLEAI_AGENT_MAX_STEPS` (default 4), `RELIABLEAI_AGENT_MAX_TOOL_CALLS` (default 2), and `RELIABLEAI_AGENT_TIMEOUT_SECONDS` (default 10). Repeated identical tool calls terminate with `repeated_tool_call`; other stop reasons include step/tool limits, invalid or unknown tools, provider failures, rate limiting, and timeouts.

To use the OpenAI-compatible provider, set `RELIABLEAI_LLM_PROVIDER=openai`, `OPENAI_API_KEY` in the local environment, and optionally `RELIABLEAI_LLM_MODEL` and `RELIABLEAI_LLM_BASE_URL`. The key is read only from the environment and is never returned or logged. If the key is missing, the app uses the fake provider. This demo's signed token is a local trusted identity mechanism; it does not replace a real identity provider, HTTPS deployment, or production account controls.

## Agent trajectory evaluation

The versioned benchmark is [`backend/src/reliable_ai/evaluation/benchmarks/agent_trajectories_v1.json`](backend/src/reliable_ai/evaluation/benchmarks/agent_trajectories_v1.json), version `1.0.0`, with 50 tasks across order lookup, refund eligibility/creation, already-refunded, unauthorized and missing orders, ambiguous/direct requests, low-confidence context, provider/tool failure, repeated calls, and execution limits. Task records are synthetic; each task runs against a fresh seeded temporary SQLite database.

From `backend/`, install the project and run:

```powershell
python -m pip install -e ".[dev]"
reliable-ai-evaluate-agent
```

The CLI writes timestamped JSON and Markdown reports to the ignored `reports/agent_evaluation/` directory. Change the location with `--output-dir`, or pass a compatible benchmark file with `--benchmark`.

Scores are fractions from 0 to 1. Task success requires the expected tool sequence, argument constraints, termination reason, and semantic tool outcome to match; final wording alone cannot make a task pass. Exact tool-sequence accuracy compares ordered tool selections. Tool-selection accuracy is the fraction of expected positional selections that match, counting missing/extra positions as incorrect (a no-tool task scores 1 when no tool is selected). Tool-argument accuracy compares controlled expected constraints against validated arguments, penalizing missing and extra calls; a no-tool task scores 1 when no tool is selected. Unnecessary-tool-call rate is the share of selected calls beyond or different from the expected sequence, averaged across tasks; it is 0 when no tool was selected. Correct-termination rate compares expected and actual termination reasons. Failure counts are grouped by task category and mismatch reason.

Reports contain task IDs, categories, tool names, statuses, and redacted trace argument values; they omit user messages and customer/order identifiers. To add a task, use a unique `RAT-NNN` ID, a category from the benchmark schema, fictional context, expected tool sequence and one argument-constraint object per selected tool, expected termination, and expected outcome. Extend the category/behavior schema and runner only when a new scenario requires it.

This benchmark uses controlled demo data, a deterministic rule-based fake provider, and fixed classifier-context fixtures. It supports reproducible trajectory regression checks, but does not represent production traffic or measure a live LLM or classifier quality.

## Current status

Phases 1–7 establish the foundation, model baseline/API, local order tools, bounded agent orchestration, trajectory evaluation, and frontend integration. Phase 8 adds local demo authentication and token-derived identity. PostgreSQL and deployment remain future work. The baseline's measured results and limitations are in [docs/DATASET.md](docs/DATASET.md). This project is not production-ready.
