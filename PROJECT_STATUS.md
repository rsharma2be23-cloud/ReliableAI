# ReliableAI continuation

## Phase 27C · conditional acceptance

[Offline results](docs/PHASE27C_RESULTS.md) show 51 → 63 strict successes on a frozen 86-case comparison, with 17/35 completed reads. Keep the optimized lexical application as the consolidation candidate. The trained ensemble remains research-only. No merge, deployment or live inference. [Separate provider adapter and release gates](docs/AGENT_EVALUATION.md#phase-27c--staged-adapter). Private results and checksums are under artifacts/phase27c in the existing security checkout.

## Phase 27B · integration held

Candidate 5808710 on security/phase27a-hardening improved offline strict success from 48/109 to 84/109. Read completion was 17/38 despite 30/30 on the older synthetic suite. Repeated HTTP p95 increased versus Phase 27. The [study and eventual integration steps](docs/PHASE27B_RESULTS.md) explain why the branch remains separate. No main merge, semantic promotion, cloud deployment or new live call. Use the [staged plan](docs/AGENT_EVALUATION.md#phase-27b-offline-evaluation-and-proposed-live-stages) only after separate review for any live use. New private evidence resides under artifacts/phase27b on E:.

## Phase 27 candidate on security/phase27a-hardening

The [completed 82-case live panel](docs/PHASE27_BASELINE.md) supersedes the partial reports below. Phase 27 offline work and [verification](metrics/ci_history.md) include decision gating, transaction recovery and bounded prediction reuse. The [frozen candidate](docs/PHASE27_RESULTS.md) passed 30/30 on the developer-authored holdout. Transfer revealed five over-abstentions and two recorder limitations. Do not promote as a drop-in replacement until those tradeoffs are reviewed against independent development data.

Private raw results and checksum manifests are under artifacts/phase27 in the Phase 26 worktree. The recheck matched 3,224 pre-existing files spanning the private evidence archive, original artifacts, security evidence and research artifacts. Main, research, deployment, worktrees and cloud resources remain separate. The next comparison needs fresh authorization and a current Free-plan check. [Offline protocol](docs/AGENT_EVALUATION.md#phase-27-prospective-oss-comparison).

## Historical checkpoints

Phases 19–20 reached origin/main at `fd8f75a69ae44478155a0d4311a8b86f66bbb3b7`. Local evidence includes 115 backend tests, the original 50 and 16 case gates, and 264 expanded evaluation passes (41 fake-provider decisions and 223 scripted checks). Live evaluation has no authorization.

Phase 21 ran the frozen study at `64013b1b74213da707c9d6bcfc6dd328d699165e`. Raw samples and the model and data hashes are in `phase21-study.json` in the private research archive on E:. Sparse logistic variants scored 24/54 on Shift-v2 versus 26/54 serving. Temperature scaling increased wrong accepted Shift-v2 cases from 0 to 9 versus the uncalibrated augmented candidate. The serving classifier was retained.

Phase 22 benchmark code and evidence source are at `9ce210d7ef6aace0ca0211bd58d6807e650c86c1`. The paired trials completed 5,760 timed requests. A four-worker cap traded lower tail latency at 24 clients for lower throughput and worse p95 at 6 and 12 clients. The default executor was retained. Raw evidence is `phase22-load.json` in the private research archive on E:.

Phase 23 adds the portfolio and role-specific résumé variants. The local integrated suite ran on `3e720cc5f2b849fac24174907244645cd6fcac58` and passed 115 backend and 18 frontend tests, all three offline evaluation gates, Ruff, TypeScript and the frontend production build. The private research archive contains a checksum index, raw samples and local test evidence. The Phase 19–20 hosted run passed all four jobs. The portfolio push is the next hosted verification checkpoint.

Phase 24A prepared credential-free smoke and 41-case panel plans for `gpt-6-luna` and `gpt-6-sol` in the E: research archive under `phase24a`. The evaluator uses the documented Chat Completions tool mode for the two official endpoints. The preparation and execution protocol is in [agent evaluation](docs/AGENT_EVALUATION.md#phase-24-live-comparison-protocol).

Local preparation passed 26 focused tests. The exact private plans passed mock transport verification at one smoke case and 41 panel cases per arm. The combined token-price reservation is $2.257920 USD for up to 336 attempts. The private archive holds the plans and result summaries.

Live requests and costs remain unmeasured. The current process has no dedicated API credential. Next checkpoint requires explicit spending authorization and a restricted project API key with access to both IDs.

Phase 24B first live smoke ran at `c5ffec55603da9aa83ae93416ffcc66e12c1bebf`. Both GPT-OSS arms passed. Qwen returned HTTP 400 on its first exchange, with no saved provider error code. The 123-case panel remains at 0. The original report and five attempts are preserved in the private E: archive. See [smoke metrics](metrics/summary.json).

The Qwen-only recheck retains sanitized provider diagnostics and permits at most two attempts. An audited checkpoint migration retains both successful GPT-OSS smokes and the shared quota history. An explicitly selected, separately scored 82-case GPT-OSS panel is available only after a completed unsuccessful Qwen recheck. The next live action is the Qwen recheck in the authenticated terminal. [Groq protocol](docs/AGENT_EVALUATION.md#first-live-smoke-and-qwen-recheck)
