# ReliableAI

ReliableAI is an engineering project for reliable AI-assisted customer support: intent classification, controlled agent workflows, and measurable reliability. Phase 1 established the monorepo foundation. **Phase 2 now includes reproducible dataset preparation and a scikit-learn intent-classification baseline.** This remains a research baseline, not a production system.

## Architecture

- `backend/`: installable Python package using FastAPI and Pydantic. The ML package downloads, validates, cleans, splits, trains, and evaluates the intent baseline. Agent, tools, policies, and database packages remain reserved for later work.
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

Vite prints the local development URL. Build the scaffold with `npm run build` from `frontend/`.

## Configuration

Copy `.env.example` to `.env` when local configuration is needed. It contains placeholders only; do not commit secrets.

## Current status

Phases 1 and 2 foundation/data baseline and Phase 3 intent inference API are implemented. The baseline is evaluated on a held-out test split; exact results and limitations are recorded in [docs/DATASET.md](docs/DATASET.md). Agent workflows, business tools, database schema, and product UI are not implemented. This project is not production-ready.
