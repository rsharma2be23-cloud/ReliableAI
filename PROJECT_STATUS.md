# ReliableAI continuation

Phases 19–20 reached origin/main at `fd8f75a69ae44478155a0d4311a8b86f66bbb3b7`. Local evidence includes 115 backend tests, the original 50 and 16 case gates, and 264 expanded evaluation passes (41 fake-provider decisions and 223 scripted checks). Live evaluation has no authorization.

Phase 21 ran the frozen study at `64013b1b74213da707c9d6bcfc6dd328d699165e`. Raw samples and the model and data hashes are in `phase21-study.json` in the private research archive on E:. Sparse logistic variants scored 24/54 on Shift-v2 versus 26/54 serving. Temperature scaling increased wrong accepted Shift-v2 cases from 0 to 9 versus the uncalibrated augmented candidate. The serving classifier was retained.

Phase 22 benchmark code and evidence source are at `9ce210d7ef6aace0ca0211bd58d6807e650c86c1`. The paired trials completed 5,760 timed requests. A four-worker cap traded lower tail latency at 24 clients for lower throughput and worse p95 at 6 and 12 clients. The default executor was retained. Raw evidence is `phase22-load.json` in the private research archive on E:.

Phase 23 curates the evaluation and benchmark evidence and verifies the final revision. Paid and live provider runs remain out of scope.
