# Hosted verification history

## Phase 27C · serving path and selected research arm

At 0e6391bf6bb328bd8a0240804e754d2a4c8a2fab, [CI 50252015419](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50252015419) passed backend, frontend, security and Docker. The Ubuntu backend logged 209 passes and one skipped public-session test. PostgreSQL 16 writer races ran there. Local PostgreSQL 18 included the public-session test and omitted the CI-only parameter for 209 passes. Frontend logged 18 passes, Docker six Chromium/axe journeys and successful restart and restore. Gitleaks, pip-audit and npm audit passed. The exact tokenizer hash finding is pinned in .gitleaksignore after comparison to the archived public asset.

[Image 50252015498](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50252015498/job/154989424167) passed both no-network capped checks. Serving peak Python RSS was 141,312 KiB and the isolated research process peaked at 229,848 KiB while also holding the serving model. The latter reproduced 39/41, 30/30, 42/44 execution, 44/44 proposal and 44/44 state checks. No external deployment.

## Phase 27B candidate

At 5808710fdf518e486720fc3803681b077fe34540, [CI 50139036018](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50139036018) passed all four jobs. Backend logged 208 passed and one skipped with PostgreSQL 16 writer tests. Local PostgreSQL 18 ran the separate public-session fixture, without the CI-only writer parameter, for 208 passes. Frontend logged 18 passes. Docker verified Compose, SQLite replay, six Chromium/axe journeys and PostgreSQL restart and restore. The security job reported no leaks or known Python dependency vulnerabilities.

[Image 50139035156](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50139035156/job/154606252595) passed with no network, one CPU and 512 MiB without additional swap. Non-root execution, assets, real model, SQLite refund creation and replay passed. Peak Python RSS was 141,404 KiB (138.09 MiB). This does not measure Render or database service memory.

## Phase 27 frozen candidate

[CI 50128210220](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50128210220) passed all four jobs after the transfer script and metrics were added at 99153722ed8b1dfbdfff7ac9181962fe1d842752. Its application, image and workflow trees matched the frozen candidate.

At da00e42affacc3a85e6a670a31fb6ee74e32f199, [CI 50126739235](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50126739235) passed backend, frontend, security and Docker. Backend logged 174 passed, 1 skipped. It includes the PostgreSQL 16 races and skips the separate public-session fixture. Local pytest included that fixture with PostgreSQL 18 and omitted the CI-only PostgreSQL parameter. Frontend logged 18 passes and npm audit found zero known vulnerabilities. Gitleaks reported no leaks and pip-audit found no known vulnerabilities. Docker logged 6 Chromium/axe passes and successful PostgreSQL restart and restore.

[Image 50126739409](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50126739409) passed on a standard Ubuntu runner. The non-root public image loaded the serving model, checked compiled assets and executed simulated refund creation and replay in SQLite under 512 MiB, no additional swap, one CPU and no network. The Python smoke process peaked at 140,896 KiB (137.59 MiB). This excludes Render service traffic and Neon.

The [Phase 19–20 push](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49369295908) passed all four jobs at `fd8f75a69ae44478155a0d4311a8b86f66bbb3b7`. Earlier Phase 19 and 20 hashes were included in that push. The table below retains the historical snapshot through the original demo documentation commit.

This snapshot covers the eight push runs located through `d0d97ec` before the metrics commit. GitHub Actions reported **7 of 8 runs successful (87.5%)** and **31 of 32 jobs successful (96.875%)**. The last seven runs passed consecutively. The first security job stopped before pip-audit. Other jobs on that same commit completed.

| Revision | Commit | Run | Jobs passed | pytest · s | Vitest · s | Chromium · s | Vite ms | Screenshot archive bytes |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 12 initial | `2d0d42b` | [49131638499](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49131638499) | 3/4 | 91 · 10.06 | 18 · 2.69 | — | 686 | — |
| 12 correction | `c90b754` | [49133945063](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49133945063) | 4/4 | 91 · 10.89 | 18 · 2.95 | — | 762 | — |
| 13 | `0432be5` | [49134837777](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49134837777) | 4/4 | 97 · 13.88 | 18 · 2.56 | — | 660 | — |
| 14 | `1aeb157` | [49135267453](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49135267453) | 4/4 | 103 · 9.56 | 18 · 3.05 | — | 753 | — |
| 15 | `f31ba86` | [49351050700](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351050700) | 4/4 | 103 · 9.81 | 18 · 2.64 | 6 · 8.0 | 739 | [941,472](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351050700/artifacts/16790467511) |
| 16 | `a590606` | [49351962412](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351962412) | 4/4 | 106 · 12.58 | 18 · 4.05 | 6 · 8.9 | 977 | [941,624](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351962412/artifacts/16791901490) |
| 17 | `6e10192` | [49353123720](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49353123720) | 4/4 | 107 · 9.75 | 18 · 2.31 | 6 · 6.0 | 575 | [941,656](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49353123720/artifacts/16789403550) |
| Demo docs | `d0d97ec` | [49356589576](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49356589576) | 4/4 | 107 · 11.13 | 18 · 3.07 | 6 · 6.7 | 756 | [942,199](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49356589576/artifacts/16792563051) |

Counts are passes and seconds reported by each tool. Every backend run logged one warning. The final runs include the Starlette TestClient / HTTPX deprecation warning. Vitest covered three files throughout. Chromium was introduced in the Docker job in Phase 15. A dash means no corresponding result was located. The build column is the frontend job's Vite step. Job log boundaries in [test_results.json](test_results.json) exclude queue time and are not billed workflow durations.

- **Backend** ran selected Ruff rules, pytest and both offline evaluation gates. Every captured benchmark summary matched the local 50-task metrics by category. Policy checks reported 16/16 on every run.
- **Frontend** ran locked dependency installation, unit tests, build and audit. The Phase 17 build processed 34 modules and emitted 255.43 kB JS (78.43 kB gzip), 24.21 kB CSS (5.83 kB gzip) and 0.59 kB HTML (0.36 kB gzip).
- **Docker** verified Compose health, inference readiness, proxying, authentication and ownership. Image listings from Phase 14 showed 147 MB backend and 21.1 MB frontend. Phase 17 explicitly verified SQLite replay after restart and PostgreSQL restart and restore counts.
- **Security** failed on the initial run. [The audit](security_audit.md) records the fixture exception and skipped step.

The four listed artifacts are GitHub's `demo-screenshots` archives. Links depend on access and retention. The inventory records metadata only. No hosted raw evaluation files appeared in the available artifact listings. Counts come from job logs and status records. The local archive retains selected excerpts rather than full logs. Earlier phases predate this workflow. The documentation push repeats the same application and does not add new test cases.
