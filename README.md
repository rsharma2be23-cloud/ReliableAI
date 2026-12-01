# ReliableAI

ReliableAI is an engineering project for reliable AI-assisted customer support: intent classification, controlled support tools, and measurable reliability. Phases 1–3 established the monorepo, a scikit-learn intent-classification baseline, and its inference API. Phase 4 adds local SQLite order and simulated refund tools. This remains a research/demo project, not a production system.

## Architecture

- `backend/`: installable Python package using FastAPI and Pydantic. The ML package prepares and serves the intent baseline; the database and tools packages provide local SQLite order lookup, refund eligibility, and simulated refunds.
- `frontend/`: minimal React + TypeScript + Vite starter with no product functionality.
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

The API listens at `http://127.0.0.1:8000`. `GET /health` reports process health. `GET /ready` returns 200 only after the model loads; it returns 503 with `{"status":"not_ready","ready":false}` when the model or metadata is missing or incompatible. Interactive API docs are at `/docs`.

## Local order and refund tools

The deterministic support tools use a local SQLite database. From `backend/`, create and seed it with fictional records (safe to repeat):

```powershell
python -m reliable_ai.database.seed
# or, after installing the package, reliable-ai-seed-demo
```

The default file is `data/reliable_ai_demo.sqlite3` at the repository root; set `RELIABLEAI_DATABASE_PATH` to override it. Database files are ignored by Git. Seed records cover eligible, already-refunded, cancelled, non-eligible, and other-customer orders.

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

## Local order and refund tools

The deterministic support tools use a local SQLite database. From `backend/`, create and seed it with fictional records (safe to repeat):

```powershell
python -m reliable_ai.database.seed
# or, after installing the package, reliable-ai-seed-demo
```

The default file is `data/reliable_ai_demo.sqlite3` at the repository root; set `RELIABLEAI_DATABASE_PATH` to override it. Database files are ignored by Git. Seed records cover eligible, already-refunded, cancelled, non-eligible, and other-customer orders.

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
    RefundRequestInput(order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-ALPHA",
                       idempotency_key="demo-request-1001"), db
)
```

`check_refund_eligibility` reports a reason code without changing data. Each tool checks the order/customer pair itself, and missing and unauthorized lookups return the same `ORDER_NOT_FOUND` result. Refund creation is a **local simulation only**; it does not contact a payment processor or transfer money. Repeating a request with the same key and order returns the original simulated refund; reusing that key for another order/customer returns `IDEMPOTENCY_KEY_CONFLICT`.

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

Vite prints the local development URL. Build the scaffold with `npm run build` from `frontend/`.

## Configuration

Copy `.env.example` to `.env` when local configuration is needed. It contains placeholders only; do not commit secrets.

## Current status

Phases 1–3 foundation, dataset baseline, and intent inference API are implemented. Phase 4 adds a local SQLite demo database and deterministic order/refund tools. The baseline is evaluated on a held-out test split; exact results and limitations are recorded in [docs/DATASET.md](docs/DATASET.md). Agent workflows, policy orchestration, PostgreSQL, and product UI are not implemented. This project is not production-ready.
