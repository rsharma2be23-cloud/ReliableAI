# Roadmap

## Phase 1 — Foundation and architecture (complete)

- Create the monorepo, package boundaries, and project documentation.
- Add FastAPI health/readiness routes and a health endpoint test.
- Add an empty React, TypeScript, and Vite scaffold.

## Phase 2 — Dataset preparation and ML baseline (implemented)

- Download and verify the pinned official Bitext customer-support dataset.
- Validate and normalize instructions, remove normalized duplicates, and create reproducible stratified splits.
- Train and compare a DummyClassifier and TF-IDF/logistic-regression Pipeline using validation-based selection and held-out test metrics.
- Save a joblib model and metadata locally; keep data and model artifacts out of Git.
- Record attribution, license, synthetic-data caveats, and measured results in `docs/DATASET.md`.

## Phase 3 — Model inference API (implemented)

- Load the Phase 2 model and metadata once during FastAPI lifespan.
- Add a validated `POST /api/v1/predict` endpoint with confidence/fallback output.
- Tie readiness to successful model loading and keep artifacts out of Git.
- Document and test model availability, validation, and inference behavior.

## Phase 4 — SQLite support tools (implemented)

- Add SQLite orders and simulated refund records with constraints and transactions.
- Seed reproducible fictional order cases.
- Implement strict, ownership-checked lookup, eligibility, and idempotent simulated refund tools.
- Cover expected, failure, rollback, and concurrent retry paths with offline tests.

## Phase 5 — Controlled agent (implemented)

- Add provider abstraction with a deterministic fake and configurable structured-call provider.
- Enforce strict tool validation, execution limits, timeout handling, loop detection, safe traces, and grounded responses.
- Cover offline provider, tool, ownership, and reliability paths.

## Phase 6 — Persistent service and product interface

- Replace or extend demo SQLite persistence with PostgreSQL configuration, schema/migrations, and service boundaries.
- Build frontend workflows against documented API contracts.
- Add integration and end-to-end evaluation.

## Phase 7 — Delivery and operations

- Add Docker-based local workflows and CI checks.
- Define cloud deployment configuration, observability, and operational readiness criteria.
- Review security, reliability, and evaluation results before any production use.

Each phase should be implemented and reviewed before moving to the next. The roadmap describes intent; later-phase behavior is not present yet.
