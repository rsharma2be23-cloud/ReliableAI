# ReliableAI continuation

Phases 19–20 reached origin/main at `fd8f75a69ae44478155a0d4311a8b86f66bbb3b7`. Local evidence includes 115 backend tests, the original 50 and 16 case gates, and 264 expanded evaluation passes (41 fake-provider decisions and 223 scripted checks). Live evaluation has no authorization.

Phase 21 ran the frozen study at `64013b1b74213da707c9d6bcfc6dd328d699165e`. Raw samples and the model and data hashes are in `phase21-study.json` in the private research archive on E:. Sparse logistic variants scored 24/54 on Shift-v2 versus 26/54 serving. Temperature scaling increased wrong accepted Shift-v2 cases from 0 to 9 versus the uncalibrated augmented candidate. The serving classifier was retained.

Phase 22 benchmark code and evidence source are at `9ce210d7ef6aace0ca0211bd58d6807e650c86c1`. The paired trials completed 5,760 timed requests. A four-worker cap traded lower tail latency at 24 clients for lower throughput and worse p95 at 6 and 12 clients. The default executor was retained. Raw evidence is `phase22-load.json` in the private research archive on E:.

Phase 23 adds the portfolio and role-specific résumé variants. The local integrated suite ran on `3e720cc5f2b849fac24174907244645cd6fcac58` and passed 115 backend and 18 frontend tests, all three offline evaluation gates, Ruff, TypeScript and the frontend production build. The private research archive contains a checksum index, raw samples and local test evidence. The Phase 19–20 hosted run passed all four jobs. The portfolio push is the next hosted verification checkpoint.

Phase 24A prepared credential-free smoke and 41-case panel plans for `gpt-6-luna` and `gpt-6-sol` in the E: research archive under `phase24a`. The evaluator uses the documented Chat Completions tool mode for the two official endpoints. The preparation and execution protocol is in [agent evaluation](docs/AGENT_EVALUATION.md#phase-24-live-comparison-protocol).

Local preparation passed 26 focused tests. The exact private plans passed mock transport verification at one smoke case and 41 panel cases per arm. The combined token-price reservation is $2.257920 USD for up to 336 attempts. The private archive holds the plans and result summaries.

Live requests and costs remain unmeasured. The current process has no dedicated API credential. Next checkpoint requires explicit spending authorization and a restricted project API key with access to both IDs.

Phase 24B adds a separate Groq Free evaluation runner. All three model profiles passed a mocked lookup smoke and the same 41 decision cases per model. A durable checkpoint preserves finished scores, failed or interrupted cases and request reservations. Groq inference is NOT RUN. The Codex process lacks the Groq key, and the account plan and run authorization are pending. See the [Groq protocol](docs/AGENT_EVALUATION.md#phase-24b-groq-free-protocol).
