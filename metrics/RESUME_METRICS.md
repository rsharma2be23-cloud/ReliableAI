# ReliableAI résumé metrics

Choose one or two bullets for the target role. Keep the workload, provider and dataset qualifiers with each number. [Measurement guide](MASTER_METRICS.md) · [Hosted verification](ci_history.md)

## Phase 25B AI Engineer bullets

- Built a binary MiniLM domain gate that cut unsupported accepts by 70.8% (96 to 28 of 590) while retaining 65 of 66 supported accepts in a frozen 696-case offline study.
- Benchmarked four rejection strategies against two reference classifiers, reaching 0.976 domain AUROC and 3.61 ms CPU p95 with the selected gate. Blocked release on three predefined reliability criteria.
- Improved correct supported acceptance from 11/106 to 63/106 compared with serving, a 49.1-point gain (paired 95% bootstrap interval +39.6 to +58.5 points).

[Evidence](MASTER_METRICS.md#phase-25b-domain-rejection). Use as research achievements. The supported sample combines 52 mapped public queries across three labels and 54 AI-authored examples across 27 labels. The 70.8% comparison uses the ungated adapted model as reference.

## Phase 25 research bullets

- **AI Engineer** — Raised accuracy from 57.1% to 98.4% on 126 held-out public queries mapped to four intents using quantized MiniLM and 247 additional examples. Blocked deployment after unsupported accepts rose from 2 to 38 out of 169.
- **ML Engineer** — Isolated a 24.6 percentage-point gain from adding 247 mapped examples to the same embedding classifier, with a paired 95% bootstrap interval of +17.5 to +32.5 points on 126 test queries across four intents.
- **Reliability** — Traced 31 of 38 unsupported accepts to confusion between withdrawal and cancellation fees despite an in-domain ECE reduction from .140 to .046 on a filtered four-intent evaluation.

[Study evidence](MASTER_METRICS.md#phase-25--does-semantic-transfer-improve-safe-coverage). These are offline results for a research candidate. Keep the four-intent scope and deployment decision explicit.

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
