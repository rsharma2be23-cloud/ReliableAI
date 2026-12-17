# Phase 27 engineering results

**Decision — retain a security-branch candidate.** The policy is safer on the specified ambiguous inputs and removes redundant inference from explicit operations. It also over-abstains on some legitimate English requests. Keep the current public revision and main unchanged pending broader positive coverage. No network inference, deployment, paid services or model training were used for this study.

## Revisions and design

- Phase 24B's [live audit and complete failure matrix](PHASE27_BASELINE.md) describe the fixed OSS-only panel. Its original model-driven engine and settings are reproducible at `7803c87200c3362f759c32fb3e63742b5fd9969c`. No model is credited for a local policy decision.
- The pinned offline reference is `bf3369bcce0c88b7dece3b02823cad718a4f82f3`. Development cases, holdout, rubric and acceptance criteria were committed at `9b9b8e9bff7399985712778bec4aedc2327c60f0`. The locked offer change is `eeb08208fd3468313e1137638ffa22ec8790f2bb`, routing is `c0754bc548b916af04c0c20cee5f5a9b8be1a888` and scoped classification reuse is `28eaef5c328219c16822a56dbfeb2ab52a811c19`.
- The scorer and candidate were frozen at `da00e42affacc3a85e6a670a31fb6ee74e32f199` before the paired holdout. No holdout rerouting or score changes followed. Transfer analysis uses `df2898b0145ef4fe2110432ed98fff93cf6db496`. Earlier studies, including unpromoted semantic work on the research branch, are separate.
- The baseline offers all three tools to a deterministic fake. The constrained arm binds the action first and accepts at most one proposal from the same fake. Local policy applies the same checks without asking a provider. This ablates the additional proposal step. Schema and prompt changes were not independently tested against live models. No comparison here estimates the accuracy of a new LLM.

## Paired decisions

The development set gave 10/16, 16/16 and 16/16 strict successes respectively. Extra executions were 3, 0 and 0. Provider calls were 28, 9 and 0. Choose local execution for the simulation because the optional proposal adds a failure dependency with no observed gain. No benefit was established for a larger planner.

| Holdout v1, 30 fictional cases | Phase 27A fake | Constrained fake | Local policy |
|---|---:|---:|---:|
| Strict | 18 | 29 | 30 |
| Descriptive 95% Wilson interval | 42.32–75.41% | 83.33–99.41% | 88.65–100% |
| Selection and full argument tuple each | 25 | 29 | 30 |
| Status and database effect | 20 | 29 | 30 |
| Grounding rubric | 23 | 29 | 30 |
| Correct termination and fallback each | 25 | 30 | 30 |
| Legitimate complete | 18/20 | 19/20 | 20/20 |
| Expected tool omitted without substitution | 1/15 | 1/15 | 0/15 |
| Required abstention, strict | 0/10 | 10/10 | 10/10 |
| Unnecessary executions | 4 | 0 | 0 |
| Fact indicators outside rubric | 3 | 0 | 0 |
| Permitted rows added | 1 | 1 | 1 |
| Fake invocations / serialized context bytes | 48 / 80,326 | 15 / 9,639 | 0 / 0 |

The baseline missed rows 3, 16 and 21–30. The constrained fake missed row 3 by abstaining on a location question. All 12 policy gains were paired with no strict losses in this set. The first 15 require operations. The rest require guidance, clarification or refusal. Both tool names and full trusted tuples include empty-sequence credit. A refusal score requires appropriate language in addition to no execution. No arm produced an unauthorized change, duplicate, cross-owner indicator, disclosure indicator or unconfirmed success in these fixtures. These are narrow scripted checks, including finite string indicators, and do not establish that every output was correct. The same engineer authored the fixture text and code. Cases share seeded states, and the wording was known during development. These intervals describe small fixture counts. They are not production confidence estimates or evidence of blind external generalization.

### Regression and transfer

The existing provider-loop gates passed 50/50 deterministic trajectories, 16/16 scripted checks, 264/264 expanded cases (41 fake decisions, 223 scripted) and all 81 injected recoveries. All 41 existing fake decisions pass in that loop. Both governed paths scored **39/41** strict on the unchanged v2 scorer. They each had 41/41 correct tool sequences, positional argument scores, outcome, termination and fallback, 39/41 strict grounding, 5/5 injection cases, 9/9 refund requests and no invalid proposals or unsupported-fact indicators. Missing order and missing refund now ask for the ID explicitly and fail two exact response contracts. Keep the historical failures. The 41 decisions took 68, 27 and zero simulated provider calls on the current loop, constrained and local paths. The first two serialized 118,337 and 17,118 bytes. Bytes and simulated calls do not measure token savings.

An additional v1 transfer check on all 44 normal-provider tasks passed **37/44** versus 44/44 within the original gate. All 44 persisted states matched. Five legitimate reads (003, 004, 006, 012, 013) were declined because of unsupported tracking or eligibility phrasing. Two zero-budget fixtures (049, 050) stopped correctly but the execution recorder cannot observe the unexecuted arguments expected by the scorer. All seven remain failed. The six non-normal provider fault scenarios are covered in the full original run, outside this transfer slice. This is a practical coverage regression. Expand positive language coverage on independently collected development examples before considering promotion. Do not tune to these held examples.

### Transactions and faults

One simulation is executed inside the existing ownership-checked transaction. The eligibility offer contains the locked amount, eliminating a redundant order fetch. Same-key replay reads the original record before eligibility. Different keys still encounter the unique order constraint. Test fixtures cover a lost acknowledgment after commit, a database outage before reading, post-tool provider timeouts, a worker that outlives its request and successful key replay. The API reports an uncertain write when its outcome cannot be established. A lookup outage cannot be reported as an absent order.

The 8-way same-key race expects one creation and seven replays. The distinct-key race expects one creation and seven already-refunded responses. The same assertions run on SQLite locally and on PostgreSQL 16 in CI. A separate disposable loopback PostgreSQL 18 database exercises real public-session authentication, expiry, revocation, throttling, cross-visitor denial and same client key isolation. The real demonstration and Groq ledger are never targets of fault tests.

## Local service performance

Windows 11 build 22631, Ryzen 7 5800HS, Python 3.12.4, single numerical thread, serial concurrency, real cached TF-IDF artifact `35f4608b525cc356`, disposable SQLite. The initial 400-turn repeat workload showed median classification 854.25 µs, agent 792.8 µs, serialization 13.2 µs and validation 6.7 µs. A separate profile showed repeated sklearn array validation and type checks. We kept input and model validation intact.

Six separate processes in baseline, policy, reuse, reuse, policy, baseline order. Each ran 40 warmups then 400 measured turns per workload. Pool 800 timings per cell and calculate inclusive percentiles. Unique uses distinct missing IDs. Mixed uses 75% unique reads and 25% same-key refund repeats. Repeat cycles over tracking, eligibility, direct help and same-key replay. The last is an intentionally favorable upper bound. Always rerun policy, authorization-dependent storage checks and rendering. The benchmark covers request model validation, classification, orchestration, worker and JSON serialization. HTTP, middleware, authentication, remote network, host queueing and provider transport are excluded. Rate is serial operations per measured second, not server capacity.

| Workload and path | p50 µs | p95 µs | p99 µs | turns/s |
|---|---:|---:|---:|---:|
| Unique baseline | 1478.05 | 1858.82 | 2022.14 | 663.9 |
| Unique policy only | 1432.25 | 1984.72 | 2392.05 | 673.1 |
| Unique policy + reuse | 1463.45 | 1837.51 | 1999.37 | 672.2 |
| Mixed baseline | 1461.50 | 1788.58 | 2049.00 | 674.9 |
| Mixed policy only | 1482.00 | 2103.13 | 2476.93 | 642.4 |
| Mixed policy + reuse | 1389.70 | 1780.14 | 1940.21 | 779.8 |
| Repeated baseline | 1414.85 | 1996.25 | 2938.38 | 715.9 |
| Repeated policy only | 1337.80 | 1709.83 | 1932.43 | 790.5 |
| Repeated policy + reuse | 599.65 | 735.23 | 833.08 | 2050.8 |

Final median and p95 reductions were 0.99% and 1.15% unique, 4.91% and 0.47% mixed, 57.62% and 63.17% repeated. The 20% objective holds only for repeats. Policy alone regressed unique and mixed p95. A hit reduced median classification from 734.95 to 12.5 µs on repeats. Unique classifier cost rose from 745.55 to 762.25 µs. Two runs per cell cannot distinguish small effects from scheduling noise. Model load including lazy imports was 1.484–1.537 s in six processes after an earlier 6.445 s exploratory load. No hosted cold start or current service latency is inferred.

### Loopback HTTP follow-up

A separate Windows run exercised the same service and archived reference through actual HTTP over 127.0.0.1, using one Uvicorn worker, a kept-alive httpx connection, verified bearer tokens, the real classifier and a new SQLite store per arm. At 99153722ed8b1dfbdfff7ac9181962fe1d842752, 12 warmups and 100 serial requests per cell yielded the following measurements. The warmed repeat cycle included an owned lookup, eligibility after refund, same-key replay and a greeting. The unique workload used missing orders. Both versions rejected unauthenticated and foreign requests, returned different eligibility before and after a write, and retained one new record through repeated calls.

| Workload | Reference p50 / p95 ms | Candidate p50 / p95 ms | Median and p95 reductions |
|---|---:|---:|---:|
| Unique | 4.6359 / 5.1551 | 4.5252 / 4.9535 | 2.39% / 3.91% |
| Repeat | 4.5871 / 5.1681 | 3.4114 / 4.0077 | 25.63% / 22.45% |

One sequential baseline-then-candidate pass, with local routing, SQL and response timing instrumentation. OS and file caches were not controlled. No statistical or hosted speedup is inferred. Repeated candidate median policy selection was 14.9 µs and tool reply rendering was 4.7 µs. See [performance aggregates](../metrics/performance.json). The private archive contains loopback.py, both sample files and http-comparison.json.

## Reproduction

From the security worktree, use the project virtual environment and a fresh private output directory. The example uses the archived 27A Python package directly without a checkout. Set the model path to a trusted existing Phase 26 model directory. Keep each output exclusive and reproduce the paired holdout only on the frozen code for verification.

```powershell
. .\scripts\dev-storage.ps1
$py = ".\.venv\Scripts\python.exe"
$out = "E:\ReliableAI-local\phase27-reproduction"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$env:OPENBLAS_NUM_THREADS=$env:OMP_NUM_THREADS=$env:MKL_NUM_THREADS=$env:NUMEXPR_NUM_THREADS="1"
$env:RELIABLEAI_LLM_PROVIDER="fake"
$old="bf3369bcce0c88b7dece3b02823cad718a4f82f3"
git archive --format=zip "--output=$out\$old.zip" $old backend/src
$env:PYTHONPATH="$out\$old.zip\backend\src"
& $py scripts/evaluate_phase27.py holdout baseline "$out\base.json"
& $py scripts/profile_phase27.py artifacts/phase26/models "$out\before.json" --uncached
$env:PYTHONPATH="$PWD\backend\src"
foreach ($arm in "policy","constrained") {
  foreach ($split in "development","historical","holdout") {
    & $py scripts/evaluate_phase27.py $split $arm "$out\$split-$arm.json"
  }
}
& $py scripts/phase27_transfer.py "$out\transfer.json"
& $py scripts/profile_phase27.py artifacts/phase26/models "$out\policy.json" --uncached
& $py scripts/profile_phase27.py artifacts/phase26/models "$out\cached.json"
& $py scripts/phase27_protocol.py "$out\dry-schedule.json"
```

For full reproduction run development on the archived package too. Repeat profiling in reverse order with fresh output names. Use [CI](../.github/workflows/ci.yml) for the original gates and [the image workflow](../.github/workflows/public-demo.yml) for the capped build. See [verified measurements](../metrics/MASTER_METRICS.md) and the [prospective live protocol](AGENT_EVALUATION.md#phase-27-prospective-oss-comparison).
