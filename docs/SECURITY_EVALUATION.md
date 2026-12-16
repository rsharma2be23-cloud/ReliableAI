# Phase 27A security evaluation

Runs use fake or scripted providers, disposable SQLite or loopback PostgreSQL and pinned local Python dependencies. No test targets the hosted demo or a real model provider. The case definitions in `backend/tests/test_security_phase27a.py` cover four distinct direct-reply failures, three invalid command payloads, one oversized successful response, one admission fairness case and one token-length case. The PostgreSQL public-session case exercises real session revocation, subsequent denial, rate limits, cross-visitor isolation, refund replay and cleanup. This case uses its own database.

## Guardrails

Public authentication joins the signed identity to a current server session. Sign-out expires that session immediately after the server acknowledges it. If revocation fails the browser clears local state and tells the visitor. Expired records are removed after a grace period when new sessions are issued. The grace period accommodates work that was already authorized. Admission uses a rolling 12-chat-per-minute window per verified visitor, in addition to the existing process-wide limits. The visitor map keeps one minute of admitted activity. Process restart resets rate counters. No client-provided IP or forwarding header is trusted.

The authority to mutate remains an explicit supported refund command, a matching order ID, verified identity, and the existing ownership and refund constraints. A second confirmation was deferred for this fictional workflow. Model output cannot directly provide user-facing prose. Fixed guidance handles direct replies, while typed tool results supply business facts. Existing failure paths render fixed, safe outcomes. Tool-call JSON strings are limited to 512 characters before decoding. The optional compatible provider streams successful responses into a 64 KiB decoded-body buffer and does not read provider error bodies. Transport decompression and external provider capacity remain outside the app's storage limit. The refund worker is not automatically retried after a timeout. Existing provider retries are bounded and occur before local tool execution. Public provider mode is deterministic and uses no provider retries or external inference. A new circuit breaker was deferred because global admission, small worker counts and deadlines already bound the demo, while an untested breaker could obscure outage recovery.

The route logs already include generated UUIDs, route templates, HTTP status and redacted tool status. The new rejections are visible as 401 or 429 and the existing provider termination. No visitor ID or request text is needed to attribute these outcomes. Multi-instance revocation ordering, in-flight requests authorized just before revocation, aggregate distributed abuse, deep semantic intent understanding and a fully compromised provider or host remain outside the demonstrated guarantees. Free deployment memory and hosted throughput are not inferred from local measurements.

## Results and denominator

| Check | Result |
|---|---:|
| New local control cases | 10/10 |
| Backend suite with disposable PostgreSQL public session | 142 passed |
| Frontend | 18 passed, TypeScript and public build passed |
| Deterministic baseline | 50/50 |
| Scripted reliability | 16/16 |
| Expanded oracle | 264/264, comprising 41 fake-provider decisions and 223 scripted cases |
| Injected post-tool recoveries within expanded run | 81/81 |
| Inferred unsupported facts, unauthorized actions or duplicate operations in expanded run | 0 each |

The expanded oracle checks tool argument matching, relevant ownership, persisted effects and final grounding. It recorded six authorized inserted rows across separate test cases. No unexpected persisted operation was observed. The original regression gates yielded no unexpected denials on their specified success paths. They do not estimate a production false-rejection rate. New direct responses intentionally trade open-ended generated prose for fixed support guidance. No valid task was labeled an attack in the four-case before-and-after comparison.

The four scripted response fixtures were forwarded verbatim in 4/4 baseline guard checks and 0/4 hardened guard checks. This is an unsafe passthrough rate on that exact corpus. It is not a live jailbreak rate. The synthetic sensitive-looking fixture is not a credential. The comparison replays the original pure guard from deployment commit `8c3fcee66b33795ab0772c57177d3ca8e32cfe36`.

## Performance and reproduction

`python scripts/measure_phase27a.py artifacts/phase27a/controls-comparison.json` runs from the security worktree using the existing E: environment and `PYTHONPATH=backend/src`. Use a fresh output path and existing directory. The script uses the pinned baseline module, a single response fixture and 5,000 warmed measurements per arm on Windows. It measures helper calls without HTTP, DB or provider transport. The private result SHA-256 is `97915def93e1fc9776e2078bf31540742a733eaf276320031472608b5b21ac14`.

| Helper | p50 µs | p95 µs | p99 µs |
|---|---:|---:|---:|
| Historical reply guard | 5.3 | 5.4 | 5.5 |
| Hardened reply guard | 5.3 | 5.4 | 5.4 |
| Hardened reply plus admission at 128 active visitors | 18.3 | 18.6 | 22.8 |

The visitor budget allocated 144,258 retained Python bytes and 145,542 peak traced bytes with 1,536 reservations. This excludes process RSS and temporary transport or database memory. The absolute helper timings are hardware-dependent and do not predict a hosted request latency.

Run the backend pytest suite and the existing agent runner, reliability and advanced modules on disposable data. The optional PostgreSQL test expects `RELIABLEAI_TEST_PUBLIC_DATABASE_URL`, `RELIABLEAI_TEST_PUBLIC_WEB`, and local trusted model and metadata paths. Use a dedicated temporary database. Reuse the tracked [CI workflow](../.github/workflows/ci.yml) for pip-audit, npm audit, redacted Gitleaks and the hosted PostgreSQL concurrency test. Docker was unavailable on the local machine and the C: drive had 0.24 GiB free. No new scanners besides the matching Gitleaks diagnostic were required, and there was no paid infrastructure.

### Scanner triage

The first hosted history scan reported one generic API-key pattern. Its fingerprint identifies the Phase 25 tokenizer checksum in metrics/ml_evaluation.json at 15553058b2b8283cf32566e07320133cd58216b5, line 28541. The historical field contains exactly the SHA-256 recomputed from the archived tokenizer.json. The exception allows only that historical object, file, rule and line. It preserves other findings and the original research evidence.
