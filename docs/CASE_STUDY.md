# ReliableAI case study

A support assistant can sound certain while checking someone else’s order or repeating a refund. The design starts with what the system can prove after a request. Which customer was verified? Which operation ran? Did the database change once? Can the answer be reconciled with the trace?

## Engineering choices

A small scikit-learn pipeline makes CPU inference reproducible. FastAPI validates the request, verifies a signed identity against the store and bounds the agent loop. An optional remote provider can propose tool calls. The service owns the action grammar, customer, request key and business results. React exposes the difference between the predicted label and the tool outcome.

The trajectory evaluator compares ordered actions, validated arguments, termination and observed outcome using isolated stores. Scripted failures include malformed calls, injection, repeated calls and provider failure. Determinism makes regressions easy to reproduce. It cannot establish live reasoning quality.

SQLite keeps setup simple. PostgreSQL trades extra operational work for concurrent independent writes. Same-key retries return the first simulation. New keys for the same order hit a second guard. A delayed-write test demonstrates why a request timeout must never promise a rollback.

## Results and lessons

The serving model classified 99.12% of the synthetic holdout correctly, yet matched just eight of 24 manually written labels. The challenger improved top-label matches but accepted more unrelated requests. Keeping the original serving model was a risk decision. See [the experiment](GENERALIZATION.md) for per-suite coverage and calibration.

One-pass inference removed repeated vectorization. In the final six-client loopback run there were zero errors in 360 timed requests, but chat tail latency increased. Optimizing the median alone would hide this problem. See [measurements](MEASUREMENTS.md) and the [hosted integration run](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49351050700).

## Resume-ready achievements

- Built a JWT-protected support agent with three typed business tools and verified one simulated write plus seven safe replays under eight simultaneous same-key requests on SQLite and PostgreSQL.
- Developed a deterministic evaluation harness covering 50 customer-support trajectories and 16 scripted reliability scenarios, with per-task state isolation and redacted reporting.
- Compared a logistic classifier with a temperature-scaled word and character SVM across synthetic and manual holdouts, identifying a calibration regression before deployment.
- Automated private Compose integration checks and six browser journeys with Playwright and axe, including cross-account isolation while a response is pending.

## Interview questions

**Why verify the user again after decoding a signed token?** A valid signature establishes who issued the claim. Resolving the user checks that the account still maps to that customer. Neither the prompt nor tool arguments may supply that identity.

**Why two uniqueness constraints?** A request key covers transport retries. A unique order covers a second submission with a new key. The transaction also checks ownership before returning a replay.

**Why measure the trace?** An appealing answer can hide an unauthorized tool, an extra side effect or the wrong stop condition. The benchmark separately scores those behaviors.

**Why keep an imperfect classifier?** The challenger’s synthetic scores and manual top-label gains came with higher false acceptance on unfamiliar requests. The decision needs a larger independent sample, realistic calibration and explicit costs for incorrect acceptance.

**What breaks at scale?** Process-local metrics and request limits fragment across replicas. Per-transaction connections add overhead. A shared gateway, operator-only telemetry, pooled connections and measured load targets come before a public rollout.
