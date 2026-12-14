# ReliableAI résumé metrics

Choose one or two bullets for the target role. Keep the workload, provider and dataset qualifiers with each number. [Measurement guide](MASTER_METRICS.md) · [Hosted verification](ci_history.md)

## AI Engineer

- Built a deterministic agent evaluator covering 50 support tasks across 13 categories. Verified tool order, arguments, termination and outcomes on 50/50 tasks, with zero unnecessary calls under fixture conditions.
- Tested 16 scripted reliability scenarios including identity spoofing, invalid tool calls, timeouts and post-write retries. All 16 met their expected policy and database outcomes.
- Instrumented agent execution to distinguish model uncertainty from execution failures. In a 50-task fixture run, recorded 88 simulated provider calls, eight expected execution fallbacks and three low-confidence signals.

[Trajectory results](trajectory_benchmark.json) · [Policy results](adversarial_evaluation.json)

## ML Engineer

- Trained a 27-intent TF-IDF logistic classifier on 16,991 support messages. Measured 99.12% accuracy and 0.9903 macro F1 on a 3,642-example synthetic holdout, then exposed a drop to 8/24 and 26/54 correct on two handwritten sets.
- Compared three classifiers using per-class scores, calibration, rejection and inference cost. Kept the serving model after a calibrated SVM improved handwritten accuracy by 5.56 percentage points on 54 cases but increased wrong accepted predictions from 3 to 13.
- Evaluated an advisory confidence threshold of 0.65 on 3,642 synthetic examples. Measured 90.91% coverage and 99.94% accuracy among the 3,311 accepted examples.

[Model evidence](ml_evaluation.json) · [Generalization study](../docs/GENERALIZATION.md)

## Software Engineer

- Verified idempotent simulated refund processing on SQLite and PostgreSQL 16. Eight concurrent same-key attempts produced one creation and seven replays per engine, with separate restart and restore checks.
- Built four GitHub Actions jobs covering 107 backend tests, 18 frontend tests, six Chromium scenarios, dependency audits and container integration checks on the Phase 17 revision.
- Measured FastAPI prediction throughput rising from 151.14 to 171.24 requests/s (+13.30%) across six-client loopback trials. Tracked a separate 22.47% chat p95 regression with the deterministic provider.

[Concurrency evidence](concurrency_results.json) · [CI results](test_results.json) · [Performance conditions](performance.json)

## Interview boundaries

Describe simulated writes and deterministic providers explicitly. The synthetic holdout and handwritten sets have different distributions. Repeating the same fixtures checks reproducibility without increasing the number of unique tasks. Avoid claims about real customers, payment volume, production uptime, live LLM quality, universal accessibility or security certification.
