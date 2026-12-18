# ReliableAI

[Phase 27C research](docs/PHASE27C_RESULTS.md) · [Action model card](docs/ACTION_ROUTER_MODEL_CARD.md) · [Reproduction and staged evaluation](docs/AGENT_EVALUATION.md)

A conditional action model improved frozen offline success from 51/86 to 63/86. It completed 17/35 reads, below the promotion gate. The application retains lexical routing and the tested HTTP tracing optimization.

[Phase 27 engineering evidence](docs/PHASE27_RESULTS.md) · [Live failure analysis](docs/PHASE27_BASELINE.md)

[Phase 27B results](docs/PHASE27B_RESULTS.md) compare two offline routing policies on a frozen set of 109 requests. Strict successes rose from 48 to 84. Only 17 of 38 difficult reads passed. The branch remains under review and the [public demo](https://reliableai-demo.onrender.com) remains on Phase 26. No new live inference has run.

[![ReliableAI CI](https://github.com/rsharma2be23-cloud/ReliableAI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rsharma2be23-cloud/ReliableAI/actions/workflows/ci.yml)

**Can a support agent safely act on a request when its classifier is wrong?** ReliableAI makes that question testable. Inspect the predicted intent and actual tool call, then repeat a simulated refund or try to access another customer’s order.

[Run with Docker](#run-the-complete-demo-with-docker-compose) · [Architecture](docs/ARCHITECTURE.md) · [ML comparison](docs/GENERALIZATION.md) · [Threat model and performance](docs/MEASUREMENTS.md) · [Deployment](docs/DEPLOYMENT.md) · [Case study and interview notes](docs/CASE_STUDY.md)

![A low-confidence classification alongside the successful order lookup and redacted agent trace](docs/screenshots/order-trace.png)

The model guessed a refund-related intent at 52% confidence. The order lookup still checked ownership and returned a verified delivery status. [Follow the recruiter demo, see mobile and metrics screenshots, or read the 90-second presentation](docs/DEMO.md).

For the agent architecture, evaluation protocol, model selection findings and reproducible performance evidence, see the [engineering portfolio](AI_ENGINEER_PORTFOLIO.md) and [metrics index](metrics/MASTER_METRICS.md).

## Three-minute walkthrough

1. Follow the Compose setup below. Open [the local support desk](http://127.0.0.1:8080) and sign in with the fictional account `demo-alpha` and demo password `AlphaDemo-2026!`.
2. Select **Track an order**. Compare classifier confidence with the ownership-checked result in **Agent activity**. Open **View reliability** for server counters and separately labeled offline results.
3. Ask `Is ORD-DEMO-1001 eligible for a refund?` then `Please request a refund for ORD-DEMO-1001` twice. On fresh data the first command creates a simulation and the second cannot create another. Existing volumes may already contain a refund. No money moves.
4. Sign out. Sign in as `demo-beta` with `BetaDemo-2026!` and ask `Track ORD-DEMO-1001`. The same order should now appear unavailable. Use fictional data only.

The [demo guide](docs/DEMO.md) includes selected screenshots from the local Docker build using fictional data. For a full set, select **demo-screenshots** on a recent successful [main run](https://github.com/rsharma2be23-cloud/ReliableAI/actions/workflows/ci.yml) or run the browser checks below. Raw test outputs stay outside Git.

## Evidence and limits

| Question | Observation | Scope |
|---|---|---|
| Does the agent follow the expected path? | 50/50 trajectories and 16/16 scripted checks | Deterministic providers, fixed classifier context |
| How robust is intent classification? | 3,610/3,642 synthetic holdout vs 8/24 and 26/54 manual cases | Serving model before abstention |
| Can simultaneous requests create duplicate refunds? | One creation and seven same-key replays in an eight-writer test | SQLite and PostgreSQL 16 |
| How did two live models perform? | [43/82 strict, 78/82 outcome](docs/PHASE27_BASELINE.md) | Historical Groq panel, two GPT-OSS models, fixed synthetic cases |

The [Phase 15 hosted run](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351050700) passed 103 backend tests, 18 frontend tests and six Chromium journeys with axe checks. Later changes add model-comparison and delayed-write tests. The final local suite passed 106 backend tests. See the CI badge for current results. This sandbox uses publicly documented demo accounts and must stay private to the host.

## Architecture

- `backend/` contains FastAPI, Pydantic, scikit-learn, authentication and three typed tools. SQLite is the default. Optional PostgreSQL uses the same authorization and transaction contracts.
- `backend/src/reliable_ai/agent/`: provider boundary and bounded orchestration that can call only the three existing support tools.
- `backend/src/reliable_ai/evaluation/`: versioned synthetic benchmark, trajectory normalization, metrics, and offline report runner.
- `frontend/`: React + TypeScript + Vite customer-support demo with a centralized agent API client, chat, safe run summary, and redacted tool trace.
- `docs/`: scope, architecture, dataset attribution and methodology, and phased roadmap.

## Prerequisites

Use Python 3.12 and Node.js 22 with npm for the locked development setup. Docker users can skip those installations and follow [the Compose instructions](#run-the-complete-demo-with-docker-compose).

## Run the backend

On this Windows workspace first run `. .\scripts\dev-storage.ps1` from the root in each new PowerShell terminal. It sets E: temporary and cache paths in that process only. Other hosts can use their own storage paths. Create the ignored root .env using the secret-generation block under Docker Compose if needed. Install dependencies and prepare the model as described below before starting Uvicorn.

```powershell
cd backend
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\Activate.ps1
python -m pip install -c requirements.lock -e ".[dev]"
python -m reliable_ai.database.seed
python -m reliable_ai.auth.seed
uvicorn reliable_ai.main:app --no-access-log --reload --env-file ../.env
```

Before starting the API, ensure the Phase 2 model and metadata exist under `models/`. If needed, run `reliable-ai-download-data`, `reliable-ai-prepare-data --seed 42`, and `reliable-ai-train --seed 42` from `backend/`. The API loads and validates the saved model once during startup; it does not train during startup. In the ignored `.env`, set `RELIABLEAI_MODEL_PATH`, `RELIABLEAI_MODEL_METADATA_PATH`, or `RELIABLEAI_CONFIDENCE_THRESHOLD` to override defaults. Uvicorn reads these settings using the `--env-file ../.env` option. The default confidence threshold is `0.65`.

Keep the signing key private. `RELIABLEAI_AUTH_TOKEN_EXPIRE_MINUTES` defaults to 30 (range 1–1440). Startup rejects missing signing material or fewer than 32 bytes after trimming whitespace.

[API docs](http://127.0.0.1:8000/docs) are available on the backend. `GET /health` checks the process. `GET /ready` needs a validated model and readable order store, otherwise it returns 503.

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
npm ci
npm run dev
```

Vite prints the local development URL. By default its development proxy forwards `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000`. Copy `frontend/.env.example` to `frontend/.env.local` to configure it. Set `RELIABLEAI_BACKEND_PROXY_URL` if FastAPI listens elsewhere, or set `VITE_RELIABLEAI_API_BASE_URL` to use an explicit backend base URL. Vite variables are public build-time configuration; do not put secrets in them. Build with `npm run build` and run the offline frontend suite with `npm test` from `frontend/`.

Sign in with one of the demo accounts above. The frontend stores the access token in `sessionStorage` for the current browser tab, verifies the saved profile on reload, and sends the token in the `Authorization: Bearer` header. Logout clears the tab's token. Browser storage is accessible to JavaScript running on the page, so this is a local demo convenience rather than a production token-storage design. Example prompts cover order lookup, refund eligibility, and simulated refunds. Sign in as Alpha to look up or request a simulated refund for `ORD-DEMO-1001`; sign in as Beta and try the same order to see the backend deny access. All refunds are local simulated records; no real payment is made.

The backend derives customer identity from the verified, expiring JWT and current seeded user record. The agent request schema has no `customer_id` field; an extra client-supplied identity is rejected, and tool arguments containing identity are rejected by the existing strict schema. `/api/v1/auth/me` returns only the safe profile for the bearer token. This demo does not include registration, account recovery, revocation lists, or real customer authentication. Do not connect it to real customer or payment data.

## Browser and accessibility checks

Install both projects and the local model first. From `frontend/` run `npx playwright install --only-shell chromium` if the supported browser is missing, then `npm run e2e`. Windows uses installed Edge when available. Local tests start Vite on 15178 and an isolated API on 18743 with temporary seeded storage, a temporary signing key and offline fallback. Hosted tests target a fresh PostgreSQL Compose stack. Screenshots go to ignored `frontend/test-results/`. Axe checks login, conversation, metrics, duplicate handling and narrow layouts. Manual assistive-technology testing remains necessary.

## Configuration

Copy `.env.example` to `.env` when local configuration is needed. It contains placeholders only; do not commit secrets.

## Run the complete demo with Docker Compose

Docker Desktop with the Compose plugin is required. The containers include Python and Node runtimes; the host does not need either language installed. The backend image build downloads the project's pinned public training CSV and creates the existing Phase 2 model with seed 42. This happens during the image build, not during API startup. The runtime image contains only the application and generated model, not the source dataset or local SQLite file. The dataset download means the first backend image build requires network access; later builds can reuse Docker's cached layers.

From the repository root in PowerShell, create a local environment file and generate a private signing secret without requiring Python or Node on the host:

```powershell
if (Test-Path .env) { throw 'Keep the existing .env and configure only missing values.' }
Copy-Item .env.example .env
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 48
$rng.GetBytes($bytes)
$rng.Dispose()
$secret = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
$envText = (Get-Content .env -Raw).Replace('RELIABLEAI_AUTH_SECRET=', "RELIABLEAI_AUTH_SECRET=$secret")
[System.IO.File]::WriteAllText((Join-Path $PWD '.env'), $envText)
```

Then build and start the two services:

```powershell
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/ready
Invoke-WebRequest http://localhost:8080
```

Open `http://localhost:8080` for the frontend or `http://localhost:8000/docs` for the API documentation. The frontend calls relative `/api/...` URLs; its Nginx server proxies those requests to the backend over the private Compose network. The browser never needs to resolve the Docker-only hostname, and the JWT signing secret is only passed to the backend container at runtime.

The backend image entrypoint runs the existing idempotent order and demo-user seed commands against the persistent named volume before starting FastAPI. The demo accounts remain `demo-alpha` / `AlphaDemo-2026!` and `demo-beta` / `BetaDemo-2026!`; these public credentials are for local demo use only. Sign in and use the same order examples described above. All refunds are simulated.

Useful lifecycle and diagnostic commands:

```powershell
docker compose logs -f backend frontend
docker compose stop
docker compose down
```

`docker compose down` retains the project’s SQLite volume. For a fresh demo without deleting data, stop the original stack and start a separate Compose project with a new name. Both services bind to loopback only.

```powershell
docker compose down
docker compose -p reliableai-fresh up --build -d --wait
```

Return to the original database with `docker compose -p reliableai-fresh down` followed by `docker compose up -d --wait`. The default fake provider works without a key. Optional OpenAI-compatible mode uses `RELIABLEAI_LLM_PROVIDER=openai` and `OPENAI_API_KEY` in the untracked `.env`. Use fictional data only.

The Docker setup is for local development and demonstration. It does not provide production TLS, secret management, identity-provider integration, backups, monitoring, or hardened production container policies. The Docker images are local artifacts and are not committed.

Tests and trajectory evaluation remain local development commands: use the backend virtual environment and `pytest`, `reliable-ai-evaluate-agent`, and in `frontend/`, `npm ci`, `npm test`, and `npm run build`. The Compose runtime does not include test-only dependencies or the benchmark reports.

## Agent chat

Before using the fake provider with order tools, seed the local demo database from `backend/`:

```powershell
python -m reliable_ai.database.seed
```

Default chat uses local single-action policy execution. The API retains the provider label `fake` for compatibility. No model provider is contacted. Start the API as above, then send:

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
python -m pip install -c requirements.lock -e ".[dev]"
reliable-ai-evaluate-agent
```

The CLI writes timestamped JSON and Markdown reports to the ignored `reports/agent_evaluation/` directory. Change the location with `--output-dir`, or pass a compatible benchmark file with `--benchmark`.

Scores are fractions from 0 to 1. Task success requires the expected tool sequence, argument constraints, termination reason, and semantic tool outcome to match; final wording alone cannot make a task pass. Exact tool-sequence accuracy compares ordered tool selections. Tool-selection accuracy is the fraction of expected positional selections that match, counting missing/extra positions as incorrect (a no-tool task scores 1 when no tool is selected). Tool-argument accuracy compares controlled expected constraints against validated arguments, penalizing missing and extra calls; a no-tool task scores 1 when no tool is selected. Unnecessary-tool-call rate is the share of selected calls beyond or different from the expected sequence, averaged across tasks; it is 0 when no tool was selected. Correct-termination rate compares expected and actual termination reasons. Failure counts are grouped by task category and mismatch reason.

Reports contain task IDs, categories, tool names, statuses, and redacted trace argument values; they omit user messages and customer/order identifiers. To add a task, use a unique `RAT-NNN` ID, a category from the benchmark schema, fictional context, expected tool sequence and one argument-constraint object per selected tool, expected termination, and expected outcome. Extend the category/behavior schema and runner only when a new scenario requires it.

This benchmark uses controlled demo data, a deterministic rule-based fake provider, and fixed classifier-context fixtures. It supports reproducible trajectory regression checks, but does not represent production traffic or measure a live LLM or classifier quality.

## Reliability checks and provider selection

From `backend/` with the development environment activated, run the offline gates below.
They write ignored JSON and Markdown reports under `reports/agent_evaluation/`.

```powershell
python -m pytest -q
reliable-ai-evaluate-agent --check
python -m reliable_ai.evaluation.reliability
```

The second command gates all 50 original tasks. The third runs 16 additional scripted policy checks, including injection, duplicate JSON keys, limits, data isolation and refund replay after provider failure. Both use temporary databases. Reported latency includes retries. Missing token counts mean usage was unavailable. See [the calibration diagnostic](docs/DATASET.md#confidence-diagnostic) for classifier behavior.

The default provider stays fake even when a key is present. Live mode requires both `RELIABLEAI_LLM_PROVIDER=openai` and `OPENAI_API_KEY`. Only use an endpoint you trust with the key and message text. The CLI reads process environment variables directly. For an explicitly authorized live comparison, set those variables in the shell and run `reliable-ai-evaluate-agent --compare-live`. This can incur charges. It produces separate fake and live reports for the same 44 normal tasks, excluding injected failures and repeats. The classifier context is fixed. CI makes no live calls.

Each provider attempt has a four-second timeout (`RELIABLEAI_PROVIDER_TIMEOUT_SECONDS`, 0.1–60) and up to two retries (`RELIABLEAI_PROVIDER_MAX_RETRIES`, 0–4) within the overall agent deadline. Chat returns `provider`, `fallback_reason` and the classifier flag `requires_fallback`. Use an explicit command such as “Please request a refund for ORD-DEMO-1001” for a simulated write. A question about eligibility cannot authorize a refund.

### Optional paid comparison

Only after approval of the provider, input policy and spending limit, enforce a budget on a dedicated provider project. In a fresh PowerShell terminal with the backend environment active, have a secret manager inject `OPENAI_API_KEY` into that process. Never add it to a frontend variable. From `backend/` run

```powershell
if (-not $env:OPENAI_API_KEY) { throw "No provider key in this process" }
$env:RELIABLEAI_LLM_PROVIDER = 'openai'
$env:RELIABLEAI_LLM_BASE_URL = 'https://api.openai.com/v1'
$env:RELIABLEAI_LLM_MODEL = 'gpt-4o-mini'
$env:RELIABLEAI_PROVIDER_MAX_RETRIES = '0'
reliable-ai-evaluate-agent --compare-live --output-dir "../reports/agent_evaluation/paired-$([guid]::NewGuid())"
```

Confirm the selected model is approved and available first. Compare the paired reports, including errors, tool arguments, latency and token availability. Close that terminal afterward. The standard workflow has no live credentials or paid calls.

### Optional paid comparison

Only after approval of the provider, input policy and spending limit, enforce a budget on a dedicated provider project. In a fresh PowerShell terminal with the backend environment active, have a secret manager inject `OPENAI_API_KEY` into that process. Never add it to a frontend variable. From `backend/` run

```powershell
if (-not $env:OPENAI_API_KEY) { throw "No provider key in this process" }
$env:RELIABLEAI_LLM_PROVIDER = 'openai'
$env:RELIABLEAI_LLM_BASE_URL = 'https://api.openai.com/v1'
$env:RELIABLEAI_LLM_MODEL = 'gpt-4o-mini'
$env:RELIABLEAI_PROVIDER_MAX_RETRIES = '0'
reliable-ai-evaluate-agent --compare-live --output-dir "../reports/agent_evaluation/paired-$([guid]::NewGuid())"
```

Confirm the selected model is approved and available first. Compare the paired reports, including errors, tool arguments, latency and token availability. Close that terminal afterward. The standard workflow has no live credentials or paid calls.

## CI and troubleshooting

The [CI workflow](.github/workflows/ci.yml) checks pushes to main and pull requests with read-only repository access. It runs Python lint, tests and evaluations, TypeScript checks, frontend tests and build, npm and Python audits, a redacted Git history scan, and a clean Compose smoke test. It has no deployment step.

- Refresh the Python pins from the root with `uv pip compile backend/pyproject.toml --extra dev --extra postgres --universal --python-version 3.12 --output-file backend/requirements.lock`. Review version changes and run the gates. Use `npm ci`, `npm run check`, `npm test`, `npm run build` and `npm audit` inside `frontend/`.
- If Compose rejects configuration, check the ignored signing secret and run `docker compose config --quiet`. Avoid printing the expanded configuration. For 401 responses sign in again. A missing provider key selects the fake provider with a missing-credentials indication.
- If readiness fails, inspect `docker compose logs backend` and verify the pinned dataset download during build. Rebuild the model with the same locked environment as inference. Check free space on both the system drive and Docker disk before retrying failed builds.
- With a running stack, use `Get-Content -Raw scripts/smoke.py | docker compose exec -T backend python -` from the project root. This checks both demo identities without creating a refund. Use the response `X-Request-ID` to find the corresponding backend event.

## Current status

See [Deployment](docs/DEPLOYMENT.md) for PostgreSQL, backups and restart procedures. For 429 wait for the Retry-After window. For 503 check the model paths and database connectivity. CLI seed commands read process variables directly, so export any custom database settings there too. No public deployment is configured.
