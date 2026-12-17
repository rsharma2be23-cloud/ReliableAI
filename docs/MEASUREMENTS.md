# Measurements and threat model

[Phase 27 profiles](PHASE27_RESULTS.md#local-service-performance) separate unique, mixed and repeated in-process turns. Only repeats cleared the 20% median and p95 goals. The current public service has not been reprofiled.

## Reproduction

Use the README's editable backend install, processed splits, saved model and activated environment. From the repository root run `python scripts/load_demo.py` and `python -m reliable_ai.ml.field_eval`. On this Windows workspace first dot-source `. .\scripts\dev-storage.ps1` to put temporary files and caches on E: for the current terminal only. No global configuration or Docker disk changes are required.

### Local HTTP measurements

Windows, Python 3.12.4, one loopback Uvicorn process, real saved scikit-learn pipeline, temporary SQLite, deterministic fake provider. Each group had six warmups, then six asynchronous clients × 30 requests using the same fictional lookup. One paired run before and after the Phase 13 changes, zero errors in each group. Timings include HTTP and exclude setup and login.

| Endpoint | Revision | p50 ms | p95 ms | p99 ms | Requests/s |
|---|---|---:|---:|---:|---:|
| Predict | Before |38.937|42.691|56.856|151.14|
| Predict | After |35.761|41.045|51.261|163.11|
| Authenticated chat | Before |45.565|51.261|64.162|129.64|
| Authenticated chat | After |40.100|45.249|57.681|144.60|
| Predict | Final audit |33.474|40.368|51.147|171.24|
| Authenticated chat | Final audit |38.077|62.779|85.162|145.69|

The final audit repeated the same workload after database calls moved to worker threads. All 360 requests succeeded. Fake-provider p50/p95/p99 were 0.017/0.024/0.033 ms. Remaining traced step times were 5.275/8.007/22.303 ms including worker scheduling. The chat tail worsened even as its median fell. The worker change allows the deadline and other coroutines to run during a database wait. Investigate contention under repeated independent trials before claiming an overall speedup.

The pipeline previously vectorized each message twice. Taking the highest probability and matching class from one pass saves that duplicate work for the trained logistic classifier. SQLite EXPLAIN showed existing primary or unique index searches for order ID, refund key and username. No additional index was justified.

Summed fake-provider time per chat (p50/p95/p99 ms) was 0.019/0.025/0.035 before and 0.020/0.023/0.031 after. Remaining traced step time was 0.430/0.707/1.088 and 0.434/0.619/0.826 respectively. The residual includes tool I/O and validation, excludes classification, authentication and transport, and is subject to rounding. These are warm, small-sample observations with other controls changing too. They cannot isolate causality, estimate production capacity or predict live LLM latency.

### Generalization check

The [follow-up comparison](GENERALIZATION.md) includes an all-class manual set, near-copy filtering and calibration experiments. The serving pipeline remains unchanged.

Field-v1 is a frozen manually written stress set, independent of training. The evaluator rejects normalized duplicates within it or across any processed split. Keep future development data separate and version new blind checks. Never tune on this set. Similar meanings can still occur across splits.

| Sample | Accuracy | Macro F1 | Mean confidence | ECE | Flagged below 0.65 |
|---|---:|---:|---:|---:|---:|
| Synthetic held-out, 27 classes |99.12%|0.9903|87.47%|0.1166|331/3642|
| Field-v1, 8 intended classes |33.33%|0.3250|25.02%|0.1983|22/24|

Accuracy uses the top label before abstention. F1 averages over true classes. ECE weights the absolute top-label confidence vs accuracy gap across ten equal-width bins by sample count. Short and typo cases scored 3/8 each, paraphrases 2/8. All four ambiguous and four unrelated queries triggered fallback and are excluded from classification and calibration metrics. The small set probes lexical shift, with subjective labels and different class coverage. Synthetic template performance overstates robustness. Collect independently labeled examples and validate calibration on a separate development sample before revisiting 0.65.

## Trust boundaries and telemetry

The API tracks tool timeouts separately from provider failures. A worker may finish a transaction after its HTTP caller has received a timeout, so counters reflect observed responses. Use the database for reconciliation.

- Treat prompts and provider output as untrusted. Require exactly one distinct user-supplied order for a tool, reject extra arguments and enforce the signed user and ownership in the service and database. Provider text cannot confirm refunds. Text guards are heuristic. Never send sensitive input to a provider.
- Reject blank signing material and overlong JWT lifetimes. Use high-entropy keys and same-origin proxies. Browser responses restrict framing, sniffing and referrers. No cross-origin API access is enabled. API responses request no caching. Do not enable access logging with query strings.
- Bound POST bodies to 16 KiB and five seconds at the API. Allow 12 demo login requests and 600 other API requests per rolling minute, per process, shared across users. Health probes are exempt. An attacker can exhaust a shared window. Use a trusted gateway with distributed per-principal controls before external use. Agent defaults cap steps/calls/time at 4/2/10 seconds. A timeout cannot undo a committed write.
- Authenticated GET `/api/v1/metrics` exposes aggregate process counters only. HTTP errors count status ≥400, auth failures count 401, tool failures count database errors, and provider fallbacks include missing credentials, timeouts, provider errors and throttling. Classifier fallback counts below-threshold predictions independently of execution fallback. Latency uses the most recent 1,024 completed requests including probes. Restart resets all counters. Use operator-only authorization and centrally managed redaction and retention before sharing telemetry beyond the private demo.
