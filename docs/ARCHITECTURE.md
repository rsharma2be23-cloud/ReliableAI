# Architecture

## Phase 27C · offline action study and request tracing

The [seven-class research model](ACTION_ROUTER_MODEL_CARD.md) runs in a serial experiment only. A scoped test override injects the selected interpreter into the real orchestrator. The existing lexical fast path runs first. A domain and risk check limits expansion to one matching read type and one exact reference. The calibrated ensemble can suggest that read or guide clarification. A classifier prediction never carries identity or write authority. Execution still uses independent schema validation, identity binding, budgets, ownership and transaction checks. The current application factory continues to use the lexical interpreter.

The HTTP tracer now uses direct ASGI response-start interception for status, timing, correlation and security headers. It passes body frames through unchanged and records metrics in a finally block. Public origin and session protections remain. No new caching of identity, authorization, eligibility or outcomes was introduced. [Controlled measurements](PHASE27C_RESULTS.md#http-recovery).

## Phase 27B read and write boundaries

The [routing study](PHASE27B_RESULTS.md) keeps the single-action executor. Basic support returns direct guidance. A full positive refund command remains the sole route to a simulated write in local policy mode. Exact reads retain the existing grammar. An additional English parser combines shipment, progress, eligibility and inquiry cues around one unambiguous reference. It limits normalized text to 600 characters and 72 tokens outside the ID. Abbreviations and bounded single-edit correction apply only to read concepts. A narrow negative shipment-state construction and embedded eligibility inquiries are distinguished from commands. Unknown or conflicting clauses do not unlock an additional capability. Unclear requests prompt for one action and one reference. Unsupported operations receive scope guidance.

Neither typo correction nor model scores can synthesize a write or change identity. The backend still binds trusted customer and idempotency context, enforces schema, tool budget and ownership, and verifies committed outcomes. The local path skips provider prompt construction. Classification reuse stays keyed to the verified identity and never caches authorization, eligibility or refund decisions. The research-only semantic index is absent from the serving path. The optional evaluation observer distinguishes validated arguments, dispatch, worker entry, completion and persisted deltas without adding raw values to the public API.

## Phase 27 decision boundary

The application selects local policy routing by default and always in public mode. Explicit local provider configuration enables a constrained proposal. The historical evaluation path retains direct provider control over proposals with the original independent validation gates. The wire-level provider field describes the configured backend. A local step can have no provider timing. The classifier informs the user but cannot grant a capability. Full-request recognition produces either guidance or a typed tool and order pair. There is no execution after guidance. A permitted operation uses the same bounded worker and ends with a typed result, eliminating the second provider exchange. See [engineering results](PHASE27_RESULTS.md).

An in-process LRU retains at most 128 copied predictions for 60 seconds. Each model lifespan uses an independent random key to digest the verified customer, threshold and exact text. No plaintext input, tool data, decision, refund, session or token is cached. Authentication and rate checks precede reuse. Policy and database checks run again on every request. The prediction endpoint bypasses the cache.

```mermaid
flowchart LR
  UI[React support desk] --> P[Nginx or Vite proxy]
  P --> A[FastAPI request limits]
  A --> J[JWT and profile verification]
  J --> I[Identity-scoped intent prediction]
  I --> O[Full-request action policy]
  O --> C[Clarification or guidance]
  O <--> F[Optional single-tool proposal]
  O --> G[Validate scope and execution budget]
  G --> T[Three ownership-checked tools]
  J --> DB[(SQLite or PostgreSQL)]
  T --> DB
  T --> R[Grounded result and redacted trace]
  R --> UI
  A --> M[Process counters and timings]
  R --> M
  M --> V[Authenticated metrics view]
  E[Offline trajectory runner] --> O
```

## What happens during a refund

```mermaid
sequenceDiagram
  participant U as Demo user
  participant A as API
  participant P as Provider
  participant T as Tool
  participant D as Store
  U->>A: Message, bearer token, request key
  A->>D: Resolve signed subject and customer
  D-->>A: Verified profile or deny
  A->>A: Match exactly one explicit operation or clarify
  opt Constrained provider configured
    A->>P: Offer that one operation
    P-->>A: Propose the same action and order or abstain
  end
  A->>A: Check command, arguments, limits and repetition
  A->>T: Bind trusted identity and request key
  T->>D: Serialize checks and write in one transaction
  alt Same key and same operation
    D-->>T: Replay original simulation
  else Missing, denied, ineligible or duplicate
    D-->>T: No new record
  else Eligible
    D-->>T: Commit one simulation
  end
  T-->>A: Typed outcome
  A-->>U: Grounded answer and safe step trace
```

Each request supplies its own text. Prior turns are browser history, not server memory. The classifier suggests an intent but never grants write access. A low-confidence label can coexist with an authorized deterministic lookup. No matching order and wrong owner have the same public outcome. See [the ML pipeline and split controls](GENERALIZATION.md).

Database calls run in worker threads. The agent deadline covers waiting for a tool, but cancellation cannot roll back work already running in a thread. A timed-out simulation reports uncertainty. Check status and reuse the original idempotency key on retry. The browser creates a new operation key for each send, so a manual repeat is instead protected by uniqueness on the order.

The authenticated reliability panel reads aggregate `GET /api/v1/metrics` on demand. It displays a separate versioned offline scorecard. Rates and latency reset with the process. Redacted request events carry server-generated correlation IDs. See [threat boundaries and measurement methods](MEASUREMENTS.md).

## Repository layout

- `backend/pyproject.toml` defines the installable Python project, runtime dependencies, development dependencies, and pytest settings.
- `backend/src/reliable_ai/auth/` contains Argon2 password helpers, signed access-token creation and verification, auth settings, response contracts, and repeatable fictional-user seeding.
- `backend/src/reliable_ai/main.py` creates the FastAPI application, loads the model during its lifespan, and registers routes.
- `backend/src/reliable_ai/api/routes/` contains HTTP route definitions for health/readiness and versioned intent prediction.
- `backend/src/reliable_ai/api/services/model_service.py` validates and loads the saved model plus metadata once at startup and serves predictions.
- `backend/src/reliable_ai/api/schemas/` defines request and response contracts.
- `backend/src/reliable_ai/ml/` contains dataset preparation and baseline training.
- `backend/src/reliable_ai/database/` manages the default SQLite store, optional PostgreSQL adapter, version checks, snapshot utility and fictional seeding.
- `backend/src/reliable_ai/tools/` validates inputs and implements ownership-checked order lookup, refund eligibility, and simulated refund requests. These functions do not depend on HTTP routes or an LLM.
- `backend/src/reliable_ai/agent/` defines the provider interface, deterministic fake provider, OpenAI-compatible provider, strict agent contracts, and bounded orchestration. `backend/src/reliable_ai/api/routes/agent.py` exposes the chat route.
- `backend/src/reliable_ai/evaluation/` validates the versioned trajectory benchmark, runs each task with an isolated local database and deterministic provider, normalizes trajectories, computes metrics, and writes local reports.
- `backend/tests/` contains backend tests.
- `frontend/` is a Vite, React, and TypeScript support demo. `src/api/auth.ts` owns login/profile requests; `src/api/agent.ts` sends the bearer token with chat requests. `src/components/` renders the run summary and redacted activity trace.
- `docs/` records project scope, architecture, and roadmap.

## API behavior

`GET /health` returns HTTP 200 with `{"status":"ok"}`. It only indicates that the process answered the request.

`GET /ready` requires a loaded model and readable orders table. It returns HTTP 503 with `{"status":"not_ready","ready":false}` when either dependency is unavailable. `/health` only checks process availability.

`POST /api/v1/predict` validates message length and whitespace, invokes the loaded scikit-learn Pipeline, and returns the predicted intent with its probability and fallback flag. See `docs/API.md` for the request and response contract.

`POST /api/v1/auth/demo-login` verifies a seeded demo user's Argon2 password hash and returns a short-lived HS256 access token with a safe profile. `GET /api/v1/auth/me` requires a valid bearer token and returns the matching current profile. `RELIABLEAI_AUTH_SECRET` is required and must contain at least 32 bytes; `RELIABLEAI_AUTH_TOKEN_EXPIRE_MINUTES` defaults to 30 (range 1–1440). Invalid and expired tokens receive a uniform 401. The database stores password hashes, not plaintext passwords.

The API does not train models. It loads local ignored model artifacts using paths from the environment or repository `models/` defaults. Requests with confidence below the configured threshold retain the model's prediction and set `requires_fallback` to true; a later component may decide how to handle that signal.

## Storage and tool transactions

SQLite begins writes with BEGIN IMMEDIATE. PostgreSQL locks the order and idempotency key in distinct advisory namespaces at READ COMMITTED isolation. Unrelated orders can proceed independently. Both engines use version 1 of the shared schema. Foreign keys and uniqueness enforce invariants even if a competing transaction wins. PostgreSQL is an opt-in Compose override with a separate volume and no database host port. See [the private deployment runbook](DEPLOYMENT.md).

`DemoDatabase` uses SQLite's standard library, a connection per operation, foreign-key enforcement, parameterized statements, and explicit transactions. The schema stores orders, simulated refunds, and demo-user records with a unique username/customer mapping and password hash. Refund rows have a unique order and idempotency key, and reference an order/customer pair together. Seed data uses fictional IDs and can be applied repeatedly without duplication. The default database path is the repository's ignored `data/reliable_ai_demo.sqlite3`; `RELIABLEAI_DATABASE_PATH` overrides it.

`lookup_order` only returns a matching order/customer pair; missing and unauthorized requests both produce `ORDER_NOT_FOUND`. `check_refund_eligibility` checks ownership, delivered status, the seeded eligibility flag, and existing refunds without mutation. `request_refund` repeats those checks inside an immediate transaction, creates a `simulated` record only when eligible, and returns an existing result on same-key retries. Reusing a key for another order/customer produces `IDEMPOTENCY_KEY_CONFLICT`. Database internals are reduced to stable `DATABASE_ERROR` results.

These functions are deterministic backend tools; no external customer system, payment service, or real money movement is connected. See the README for initialization and examples.

## Agent workflow and provider boundary

`POST /api/v1/agent/chat` requires a verified bearer token. Its request accepts message text and an optional idempotency key; `customer_id` is not part of the schema and is rejected as an extra field. Authentication verifies signature and expiration, then resolves the current seeded user and passes that profile's customer ID to the agent. The endpoint invokes the loaded intent classifier and passes predicted intent/confidence to the provider. The orchestration layer rejects unknown tools and malformed/extra arguments, validates order IDs, and supplies token-derived customer identity and the request idempotency key itself. Tool execution delegates only to the Phase 4 functions; the LLM never receives database, SQL, shell, or URL access.

The provider interface is asynchronous. `FakeProvider` is a deterministic local test/development double and is selected when no usable key is configured. `OpenAICompatibleProvider` uses structured chat-completion tool calls; provider name, model, base URL, and limits are configured through environment variables. `OPENAI_API_KEY` is read from the environment only. Provider errors, rate limits, malformed replies, and timeouts produce safe termination codes without returning internal details.

Agent execution is limited by `RELIABLEAI_AGENT_MAX_STEPS`, `RELIABLEAI_AGENT_MAX_TOOL_CALLS`, and `RELIABLEAI_AGENT_TIMEOUT_SECONDS`. Repeated identical tool name/argument pairs are detected before a second execution. The response trace is ordered by provider step and includes `step_number`, `tool_name`, redacted `validated_arguments`, `tool_result_status`, `duration_ms`, and `termination_reason`; messages and identifier values are not logged or returned in the trace.

Tool-backed final messages are rendered from typed tool results, not provider prose. Thus order details and refund outcomes stay grounded in database results, and a failed refund result cannot be turned into a success claim. Refund records and all related statements remain simulated. Customer identity comes from the verified token, not request fields or LLM tool arguments. The demo uses fixed fictional local credentials and does not include registration, account recovery or a real identity provider. The public variant enforces visitor throttling and server-side revocation.

## Frontend agent integration

The frontend sends chat `text` and a generated `idempotency_key` to `/api/v1/agent/chat` with `Authorization: Bearer <token>`. It signs in through `/api/v1/auth/demo-login`, restores the safe profile through `/api/v1/auth/me`, and clears the token on logout or 401. The token lives in tab-scoped `sessionStorage`, which page JavaScript can read; this is a local demo choice. In local development, Vite proxies `/api`, `/health`, and `/ready` to `RELIABLEAI_BACKEND_PROXY_URL` (default `http://127.0.0.1:8000`). `VITE_RELIABLEAI_API_BASE_URL` optionally selects a direct API base URL; it is public configuration and must never contain a secret. A direct cross-origin backend must separately allow the frontend origin.

The chat displays the fictional profile authenticated by the backend token. Tool trace views show step number, tool name, safe status label, duration, and termination reason while hiding argument values. The compact summary shows intent, confidence, step/tool counts, and stop reason. Refund success UI is enabled only by a `request_refund` trace status of `REFUND_CREATED` or `IDEMPOTENT_REPLAY`; every success is labeled simulated. Failed or unavailable responses display a generic safe message and never reveal backend details. The interface is a demo and does not connect to real customers, orders, or payment processing.

## Trajectory evaluation

The benchmark at `backend/src/reliable_ai/evaluation/benchmarks/agent_trajectories_v1.json` is versioned `1.0.0` and contains 50 fictional tasks. Cases cover lookup, refund decisions and outcomes, authorization/missing data, direct and ambiguous messages, low-confidence classifier context, provider/tool failures, loop detection, and execution limits. Each task runs against a fresh seeded temporary SQLite file, so state-changing refund tasks cannot influence later tasks.

The runner calls the existing `AgentOrchestrator` and reuses its ordered trace. The API trace keeps identifiers redacted; the evaluator joins internally captured deterministic fake-provider arguments for scoring and emits only redacted argument values in reports. It injects fixed classifier context, including low-confidence fixtures, so this benchmark evaluates agent trajectories rather than model quality.

Metrics are fractions from 0 to 1. Task success requires the expected sequence, argument constraints, termination reason, and semantic tool outcome to match. Sequence accuracy compares ordered tool selections; selection accuracy is positional and penalizes missing/extra calls. Argument accuracy checks task-defined constraints and penalizes missing/extra calls. Unnecessary-call rate measures selected calls that exceed or differ from expectation; direct no-tool tasks have zero unnecessary calls. Termination accuracy compares the declared stop reason. Category and failure-reason counts identify trajectory mismatches. Per-category values are macro averages across tasks in that category.

Run `reliable-ai-evaluate-agent` from `backend/`; reports are written under the ignored root `reports/agent_evaluation/`. Each JSON/Markdown report records benchmark version, timestamp, task count, overall/category metrics, and redacted failure summaries. Add tasks using unique `RAT-NNN` IDs and existing schemas; use only fictional context and specify sequence, argument constraints, termination reason, and outcome. Extend the category/behavior enums and deterministic runner only for new scenario types.

The data and provider are synthetic and deliberately deterministic. The scores establish repeatable regression checks, not expected production performance. The fake provider is rule-based, and the runner does not call a live LLM or score the classifier's predictions.

## Provider execution and measurements

The application defaults to local policy execution. The historical runner uses the fake provider by default. The OpenAI-compatible adapter limits each attempt within one overall agent deadline. Network failures, timeouts, 408, 429 and selected 5xx responses can retry with exponential delays starting at 250 ms. A numeric Retry-After of up to five seconds can extend the delay. Longer or unsupported directives stop retries. Malformed completions and invalid tool arguments fail closed. A failed live exchange never triggers a second agent run. The last verified tool result remains available on provider failure.

An order must occur in the request. The write tool also requires a matching explicit refund command. This conservative English grammar can reject paraphrases. The provider receives user text, which may contain identifiers, and only a reason code from the tool. The server supplies authenticated identity and the idempotency key. Reuse a key for retries of the same operation.

FastAPI issues a fresh X-Request-ID and logs a JSON event with a route template, status, duration and bounded agent trace. Compose disables default access logs to avoid recording raw request targets. Provider latency includes backoff and excludes tool execution. Token totals cover only completions with valid usage metadata. The stable scores and per-task results exclude variable measurements. Error tasks count non-completed runs or database failures, including deliberate negative tests. Low classifier confidence is counted separately from execution fallback.

The original benchmark can wrap an injected provider. The paired CLI selects normal cases for both providers. Scripted adversarial probes use fresh seeded databases and check actual write counts. Neither suite measures production traffic.

## Local Docker Compose deployment

The root `compose.yaml` runs a non-root FastAPI backend and a static React frontend served by Nginx. Nginx proxies browser requests under `/api/`, plus `/health` and `/ready`, to the backend on the Compose-only service network. The browser uses same-origin requests and does not need a Docker service hostname in its build configuration.

The backend image build installs the project from `backend/pyproject.toml`, downloads the dataset from its pinned public revision, prepares it and trains the existing Phase 2 pipeline with seed 42. It copies the generated model and metadata into the runtime image; neither the dataset nor ignored host artifacts are part of the Docker build context. This work is done at image build time, not API startup. A clean first build requires access to the pinned dataset URL. The frontend uses `npm ci` and the committed npm lockfile before producing static assets.

The backend entrypoint safely reruns the existing order and authentication seed routines against the SQLite path in the persistent `reliableai-demo-data` named volume. Compose waits for backend readiness (which includes successful model loading) before starting the frontend. Both service health checks use existing HTTP health/readiness behavior or the static frontend root. Configuration is supplied at runtime through Compose; `.env.example` is placeholders only, and `RELIABLEAI_AUTH_SECRET` must be set in the ignored local `.env` before Compose starts.

This configuration is a local demo deployment, not a production topology. It has no TLS termination, production secret manager, database backup process, or real identity provider. `docker compose down` keeps demo database state; removing the named volume resets it.
