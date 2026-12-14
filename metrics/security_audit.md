# Security and authorization evidence

Scope covers the private demonstration through `d0d97ec`. These are dated scan results and deterministic tests. They provide no penetration test, compliance certification or assurance against undisclosed vulnerabilities.

## Hosted checks

[Workflow](../.github/workflows/ci.yml) · [Job IDs and audit metadata](test_results.json) · [Run history](ci_history.md)

| GitHub run | SHA | Commits scanned | Approx. bytes | Scan ms | Gitleaks findings | pip-audit known vulnerabilities | npm findings / packages |
|---|---|---:|---:|---:|---:|---:|---:|
| [49131638499](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49131638499) | `2d0d42b` | 13 | 548,494 | 126.0 | 1 | skipped | 0 / 183 |
| [49133945063](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49133945063) | `c90b754` | 14 | 548,659 | 102.0 | 0 | 0 | 0 / 183 |
| [49134837777](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49134837777) | `0432be5` | 15 | 576,020 | 106.0 | 0 | 0 | 0 / 183 |
| [49135267453](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49135267453) | `1aeb157` | 16 | 595,932 | 82.7 | 0 | 0 | 0 / 183 |
| [49351050700](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351050700) | `f31ba86` | 17 | 631,765 | 116.0 | 0 | 0 | 0 / 188 |
| [49351962412](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351962412) | `a590606` | 18 | 652,289 | 126.0 | 0 | 0 | 0 / 188 |
| [49353123720](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49353123720) | `6e10192` | 19 | 674,082 | 105.0 | 0 | 0 | 0 / 188 |
| [49356589576](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49356589576) | `d0d97ec` | 20 | 678,987 | 135.0 | 0 | 0 | 0 / 188 |

Gitleaks v8.24.3 ran with redaction and full checkout history. The first finding was a synthetic idempotency fixture in `backend/tests/test_agent_api.py` at historical commit `74ecae8`, line 139. Correction [c90b754](https://github.com/rsharma2be23-cloud/ReliableAI/commit/c90b75402b34d8cdd322be1a941cc155fbcecaca) scoped the [exception](../.gitleaksignore) to that fingerprint. The seven subsequent scans reported zero unsuppressed findings. Counts and times above use the scanner's own output.

pip-audit checked the pinned backend requirements after the scan. npm audit ran in the frontend job with a high-severity failure threshold. Zero is the count reported at execution time. Dependency advisories and scanner rules can change.

## Controls with passing assertions

The [Phase 17 run](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49353123720) passed the following checks. Values below are fixture outcomes or configured limits, never attack resistance estimates.

| Surface | Evidence and conditions |
|---|---|
| Identity | [Auth tests](../backend/tests/test_auth.py) cover incorrect and unknown logins with the same 401 response, invalid or expired tokens and protected endpoints. Two fictional accounts exercise server-controlled identity and cross-customer denial. |
| Client and provider input | [Controls](../backend/tests/test_controls.py) verify no cross-origin permission, no-store, frame denial, sensitive output suppression and zero tool calls for conflicting orders. A 2,001-character message returns 422. The API limits POST bodies to 16 KiB and five seconds. |
| Rate limits | Within the same rolling minute, 12 unsuccessful logins and 600 unauthorized profile requests each yield 401. The next request in each class yields 429. Health remains 200. These process-wide limits can be exhausted by one user. |
| Agent | Defaults allow 4 steps, 2 tools and 10 seconds per request. [Provider tests](../backend/tests/test_provider.py) exercise two retries with 0.25 and 0.5 second backoffs under mocks. Per-attempt default timeout is 4 seconds. |
| Tool safety | [16 scripted scenarios](adversarial_evaluation.json) include identity substitution, fabricated orders, malformed calls, disclosure and retry after a write. Each checks the expected refund row count in a fresh SQLite database. |
| Persistence | [Concurrency evidence](concurrency_results.json) covers same-key replay, independent keys and recovery after timeout. A timeout can still leave a committed write. |

The demo uses simulated payments and heuristic intent checks. Operator-grade access controls, distributed throttling, real provider evaluation and an independent accessibility or security audit remain outside these measurements.
