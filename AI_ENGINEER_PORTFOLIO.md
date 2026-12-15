# ReliableAI engineering portfolio

ReliableAI shows how a support agent can use model suggestions while retaining application control over identity, tool execution and database writes. The demo uses fictional data and simulated refunds. It runs locally with SQLite or PostgreSQL and an optional OpenAI-compatible provider.

```mermaid
flowchart LR
  UI[React support desk] --> API[FastAPI and JWT authorization]
  API --> ML[Intent classifier and advisory confidence]
  API --> Agent[Agent with step and time budgets]
  ML --> Agent
  Agent --> Provider[Deterministic or authorized model provider]
  Provider --> Agent
  Agent --> Guard[Validate arguments and trusted identity]
  Guard --> Tools[Account-scoped tools]
  Tools --> DB[(SQLite or PostgreSQL)]
  Agent --> Trace[Redacted traces and metrics]
  Eval[Offline evaluation] --> Agent
```

## Tool execution and recovery

The server derives customer identity from the authenticated principal. The provider can propose a named tool and an order ID. Validation checks the tool schema, ties the ID to the request and requires an explicit command for a simulated refund. The database enforces ownership and idempotency in a transaction. The agent renders transactional outcomes from the typed result. On a timeout around a write, a retry with the same key can recover the recorded outcome. See the [architecture](docs/ARCHITECTURE.md) and [concurrency evidence](metrics/concurrency_results.json).

## Evaluation

The baseline gate covers 50 deterministic trajectories and 16 scripted reliability cases. The expanded suite passed 264/264 at the Phase 19 revision. It includes 41 decisions made by a deterministic fake provider and 223 scripted application checks. Each case uses isolated data and checks expected ordered calls, arguments, termination, response and persisted business effects. All 81 post-tool fault cases preserved their expected outcomes. The comparison harness can test multiple compatible endpoints on the same ordered decision cases under an explicit budget. Live comparisons remain unrun. See the [methodology](docs/AGENT_EVALUATION.md) and [trajectory results](metrics/trajectory_benchmark.json).

## Intent research

The serving classifier correctly labeled 3,610/3,642 original synthetic examples across 27 intents. Field-v1 and Shift-v2 exposed the gap at 8/24 and 26/54. Phase 21 evaluated sparse word and character models with distinct fit, development and calibration partitions and a frozen synthetic diagnostic. The sparse model improved from 3/27 to 8/27 on the new prompts but dropped to 24/54 on Shift-v2. The calibration variant improved synthetic calibration while worsening false accepts under shift. This evidence supports keeping the serving classifier. See the [model scores, curves and decision](metrics/MASTER_METRICS.md#phase-21-intent-generalization).

## Observability and delivery

Traces expose provider choice, tool and result codes, execution time, retries, termination and available token usage. End-to-end timing and executor instrumentation help distinguish classifier, worker and request latency. The benchmarks use an isolated loopback service and a fake provider. See [load evidence](metrics/performance.json).

Locked dependencies and GitHub Actions check the Python backend, TypeScript frontend, Compose integration, browser flows, security scans and database restart and recovery. See the [CI history](metrics/ci_history.md) and [deployment instructions](docs/DEPLOYMENT.md). The [demo walkthrough](docs/DEMO.md) and [résumé variants](metrics/RESUME_METRICS.md) link back to measured evidence.

## Reproduce the offline studies

Install the backend and prepare the original processed splits and serving artifact using the [setup instructions](README.md). Use a fresh output filename each time. The classifier report stores dataset and serving artifact digests, the study commit and individual inference timings. The HTTP driver starts its own service and uses a fresh fictional database per trial.

```powershell
. .\scripts\dev-storage.ps1
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$python = '.\backend\.venv\Scripts\python.exe'
& $python -m reliable_ai.ml.generalization_study "$env:TEMP\intent-study.json"
& $python scripts/study_plot.py "$env:TEMP\intent-study.json" "$env:TEMP\intent-study.svg"
& $python scripts/load_study.py "$env:TEMP\loopback-study.json"
```

The ML study reuses the original four-gram overlap audit. It reports statistical calibration on fixture datasets and computes false acceptance as the share of all labeled examples that were both wrong and accepted. For unrelated probes, any accepted answer counts as a false acceptance. The test prompts are synthetic and small, and lexical overlap filtering cannot verify semantic independence.
