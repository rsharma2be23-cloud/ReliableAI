# ReliableAI résumé metrics

## Phase 27C · bounded, reproducible achievements

- **Applied NLP** — Trained and compared four seven-class action classifiers. A calibrated, policy-gated ensemble raised offline task success from 51/86 to 63/86 and completed 17/35 required reads versus 5/35, with zero unnecessary tools on 46 direct cases.
- **Backend engineering** — Replaced HTTP middleware task handoffs with direct ASGI tracing and measured an 8.53% lower repeated-request p95 and 17.70% higher serial throughput on authenticated loopback tests spanning three processes per arm.
- **AI reliability** — Built a resumable two-model evaluation adapter with shared quota accounting. Exercised 96 mocked cases, including a paired historical panel and separate rate-limit, recovery and identity checks. Verified a 224.46 MiB Python peak in a 512 MiB container with serving and research models.

[Evidence and scope](../docs/PHASE27C_RESULTS.md). The ensemble is research-only. Do not describe fixture results as production traffic or live-model accuracy.

## Phase 27B · defensible offline results

- **AI engineering** — Built a policy-controlled support agent and improved strict task completion from 48/109 to 84/109 on a frozen, mixed public and synthetic offline suite. Completed 17/38 difficult reads with zero unnecessary tool executions on 64 direct-response cases.
- **ML evaluation** — Screened against 60,659 normalized historical strings, compared lexical, TF-IDF and quantized MiniLM suggestions, and withheld MiniLM when its 4.02 ms p95 exceeded a 1 ms incremental budget despite three additional development hits.
- **Backend reliability** — Separated proposed, validated and executed tools from persisted effects, verified 44/44 transfer database states and 81/81 offline recovery cases, and tested a non-root container under a 512 MiB limit.

[Method and limitations](../docs/PHASE27B_RESULTS.md). These are bounded offline results. Do not describe them as live LLM accuracy, production speedups or proof of universal safety.

## Phase 27 evidence-backed options

- **AI engineering** — Audited 82 archived live GPT-OSS decisions against 148 request reservations, separating 43 strict passes from 78 outcome passes and identifying all 18 refund contract failures. [Original scores and verification](../docs/PHASE27_BASELINE.md).
- **Agent reliability** — Improved paired offline task completion from 18/30 to 30/30 and eliminated four unnecessary tool calls on developer-authored cases using server-bound action selection. The separate v1 transfer score was 37/44. [Revisions and limitations](../docs/PHASE27_RESULTS.md).
- **Backend performance** — Reduced repeated-turn p95 from 1.996 to 0.735 ms (63.17%) over 800 serial in-process samples per arm with bounded identity-scoped prediction reuse. Unique-turn p95 improved only 1.15%. [Benchmark design and raw aggregates](../docs/PHASE27_RESULTS.md#local-service-performance).
- **ML engineering** — Retained the serving model after reliability review, reducing repeated classification median from 734.95 to 12.50 µs over the same 800-turn local workload. This is a reuse measurement, with no change in classifier quality. [Model decision](../docs/GENERALIZATION.md) · [measurement](../docs/PHASE27_RESULTS.md#local-service-performance).

Choose one or two bullets for the target role. Keep the workload, provider and dataset qualifiers with each number. [Measurement guide](MASTER_METRICS.md) · [Hosted verification](ci_history.md)

## Phase 27A security research

- Hardened an AI support demo with server-side visitor revocation, per-visitor rate limits and bounded provider responses. Blocked untrusted prose in 4/4 frozen local fixtures that passed through the baseline.
- Verified 264/264 offline trajectory and fault cases with zero unsupported facts, unauthorized actions or duplicates under the oracle, plus 81/81 injected post-tool recoveries. The publicly deployed revision was outside this test.

## AI Engineer

Three-bullet version

- Built an evaluator that passed 264 isolated support cases, including 41 deterministic provider decisions and 223 scripted reliability checks against ordered tool calls, arguments and database effects. [Evidence](trajectory_benchmark.json)
- Verified recovery in 81/81 post-tool failure cases, including provider errors, rate limits and timeouts. [Evidence](trajectory_benchmark.json)
- Verified one simulated refund and seven idempotent replays from eight concurrent same-key requests per engine on SQLite and PostgreSQL 16. [Evidence](concurrency_results.json)

For the five-bullet version, add

- Preserved 50/50 baseline trajectories and 16/16 scripted policy checks as separate CI gates. [Evidence](MASTER_METRICS.md)
- Built an opt-in model comparison harness with request, token and cost bounds, verified by six mocked tests. [Evidence](../docs/AGENT_EVALUATION.md)

## Applied AI Engineer

Three-bullet version

- Evaluated 27-intent classification on 3,642 original synthetic inputs and exposed a generalization gap between 99.12% accuracy and 26/54 correct on handwritten Shift-v2 prompts. [Evidence](ml_evaluation.json)
- Tested 264 support scenarios in disposable databases, including 41 fake-provider decisions and 223 scripted checks. [Evidence](trajectory_benchmark.json)
- Retained the deployed classifier after temperature scaling raised wrong accepted Shift-v2 predictions from zero to nine for an experimental candidate. [Evidence](ml_evaluation.json)

For the five-bullet version, add

- Compared calibration, coverage and rejection on 27 frozen AI-authored prompts and 16 unrelated probes. [Evidence](MASTER_METRICS.md#phase-21-intent-generalization)
- Validated transaction replay under eight simultaneous same-key requests per engine. [Evidence](concurrency_results.json)

## LLM Engineer

Three-bullet version

- Implemented structured agent evaluation across 41 fake-provider decisions and 223 scripted reliability cases, with checks for grounding, unauthorized writes and termination. [Evidence](trajectory_benchmark.json)
- Built a model comparison harness with explicit opt-in and attempt, token and cost accounting, validated in six mocked tests. [Evidence](../docs/AGENT_EVALUATION.md)
- Verified 81/81 expected post-tool recovery outcomes under scripted provider faults. [Evidence](trajectory_benchmark.json)

For the five-bullet version, add

- Verified 16/16 offline policy cases covering invalid tool calls, identity spoofing and retry after a write. [Evidence](adversarial_evaluation.json)
- Traced 88 simulated provider calls across the original 50-task benchmark, including eight expected execution fallbacks. [Evidence](trajectory_benchmark.json)

## ML Engineer

Three-bullet version

- Trained a 27-intent TF-IDF logistic classifier on 16,991 support messages. Measured 99.12% accuracy and 0.9903 macro F1 on a 3,642-example synthetic holdout, then exposed a drop to 8/24 and 26/54 correct on two handwritten sets.
- Compared three classifiers using per-class scores, calibration, rejection and inference cost. Kept the serving model after a calibrated SVM improved handwritten accuracy by 5.56 percentage points on 54 cases but increased wrong accepted predictions from 3 to 13.
- Evaluated an advisory confidence threshold of 0.65 on 3,642 synthetic examples. Measured 90.91% coverage and 99.94% accuracy among the 3,311 accepted examples.

[Model evidence](ml_evaluation.json) · [Generalization study](../docs/GENERALIZATION.md)

For the five-bullet version, add

- Compared four sparse model configurations with distinct fit, development, calibration and evaluation partitions. Word plus character features improved the frozen synthetic diagnostic from 3/27 to 8/27, with a Shift-v2 regression from 26/54 to 24/54. [Evidence](ml_evaluation.json)
- Measured the latency cost of the word plus character candidate at 1.214 ms median versus 0.497 ms for serving over 270 warmed single-example predictions per model. [Evidence](ml_evaluation.json)

## Software Engineer

- Verified idempotent simulated refund processing on SQLite and PostgreSQL 16. Eight concurrent same-key attempts produced one creation and seven replays per engine, with separate restart and restore checks.
- Built four GitHub Actions jobs covering 107 backend tests, 18 frontend tests, six Chromium scenarios, dependency audits and container integration checks on the Phase 17 revision.
- Measured FastAPI prediction throughput rising from 151.14 to 171.24 requests/s (+13.30%) across six-client loopback trials. Tracked a separate 22.47% chat p95 regression with the deterministic provider.

[Concurrency evidence](concurrency_results.json) · [CI results](test_results.json) · [Performance conditions](performance.json)

## Interview boundaries

Describe simulated writes and deterministic providers explicitly. The synthetic holdout and handwritten sets have different distributions. Repeating the same fixtures checks reproducibility without increasing the number of unique tasks. Avoid claims about real customers, payment volume, production uptime, live LLM quality, universal accessibility or security certification.
