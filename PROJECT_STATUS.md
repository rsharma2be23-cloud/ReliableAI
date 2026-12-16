# ReliableAI continuation

## Phase 25B research checkpoint

[Domain rejection](metrics/MASTER_METRICS.md#phase-25b-domain-rejection) froze at 9b4c597, ran at 33101e7 and recorded results at 2086700. The binary gate reduced unsupported accepts from 96 to 28 of 590 while retaining 65/66 supported accepts relative to adapted MiniLM. Three constraints failed against serving. Keep TF-IDF at .65. Research only, no optional model enabled. Local Ruff, 145 backend tests and all three offline gates passed. Private evidence is in artifacts/phase25b. Keep the branch separate from main and preserve the paused Groq evaluation.

## Phase 25 research checkpoint

Research branch only, based on 7803c872. Main stays pinned for Phase 24B. The operator reported the separate GPT-OSS panel paused at 46/82 on its local daily limit. No requests or checkpoint updates were part of this study. The Phase 24 notes below describe earlier milestones.

The [frozen protocol](docs/TRANSFER_STUDY.md) at cdb9e12 and study at 4d04010 produced [verified results](metrics/MASTER_METRICS.md) at 1555305. The adapted head scored 124/126 vs 72/126 on four mapped intents but accepted 38/169 unsupported queries vs 2/169. Keep serving unchanged. Local tests passed 137/137 plus 50/50, 16/16 and 264/264 offline cases. Private evidence is in the research worktree under artifacts/phase25/run-v1. Next research needs independent OOD calibration and fresh full-taxonomy blind data. Keep the branch separate while Phase 24B is active.

## Earlier checkpoints

Phases 19–20 reached origin/main at `fd8f75a69ae44478155a0d4311a8b86f66bbb3b7`. Local evidence includes 115 backend tests, the original 50 and 16 case gates, and 264 expanded evaluation passes (41 fake-provider decisions and 223 scripted checks). Live evaluation has no authorization.

Phase 21 ran the frozen study at `64013b1b74213da707c9d6bcfc6dd328d699165e`. Raw samples and the model and data hashes are in `phase21-study.json` in the private research archive on E:. Sparse logistic variants scored 24/54 on Shift-v2 versus 26/54 serving. Temperature scaling increased wrong accepted Shift-v2 cases from 0 to 9 versus the uncalibrated augmented candidate. The serving classifier was retained.

Phase 22 benchmark code and evidence source are at `9ce210d7ef6aace0ca0211bd58d6807e650c86c1`. The paired trials completed 5,760 timed requests. A four-worker cap traded lower tail latency at 24 clients for lower throughput and worse p95 at 6 and 12 clients. The default executor was retained. Raw evidence is `phase22-load.json` in the private research archive on E:.

Phase 23 adds the portfolio and role-specific résumé variants. The local integrated suite ran on `3e720cc5f2b849fac24174907244645cd6fcac58` and passed 115 backend and 18 frontend tests, all three offline evaluation gates, Ruff, TypeScript and the frontend production build. The private research archive contains a checksum index, raw samples and local test evidence. The Phase 19–20 hosted run passed all four jobs. The portfolio push is the next hosted verification checkpoint.

Phase 24A prepared credential-free smoke and 41-case panel plans for `gpt-6-luna` and `gpt-6-sol` in the E: research archive under `phase24a`. The evaluator uses the documented Chat Completions tool mode for the two official endpoints. The preparation and execution protocol is in [agent evaluation](docs/AGENT_EVALUATION.md#phase-24-live-comparison-protocol).

Local preparation passed 26 focused tests. The exact private plans passed mock transport verification at one smoke case and 41 panel cases per arm. The combined token-price reservation is $2.257920 USD for up to 336 attempts. The private archive holds the plans and result summaries.

Live requests and costs remain unmeasured. The current process has no dedicated API credential. Next checkpoint requires explicit spending authorization and a restricted project API key with access to both IDs.

Phase 24B first live smoke ran at `c5ffec55603da9aa83ae93416ffcc66e12c1bebf`. Both GPT-OSS arms passed. Qwen returned HTTP 400 on its first exchange, with no saved provider error code. The 123-case panel remains at 0. The original report and five attempts are preserved in the private E: archive. See [smoke metrics](metrics/summary.json).

The Qwen-only recheck retains sanitized provider diagnostics and permits at most two attempts. An audited checkpoint migration retains both successful GPT-OSS smokes and the shared quota history. An explicitly selected, separately scored 82-case GPT-OSS panel is available only after a completed unsuccessful Qwen recheck. The next live action is the Qwen recheck in the authenticated terminal. [Groq protocol](docs/AGENT_EVALUATION.md#first-live-smoke-and-qwen-recheck)
