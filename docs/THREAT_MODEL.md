# ReliableAI public demo threat model

Phase 27A starts from deployed commit 8c3fcee. The live service uses a deterministic provider, one non-root worker and a dedicated PostgreSQL store with verified TLS. The threat model also covers an optional untrusted provider in local runs.

| Boundary | Protected assets and failure mode | Existing controls | Priority |
|---|---|---|---|
| Browser to API | Visitor identity, token replay after sign-out, quota exhaustion | Signed expiring JWT, same-origin UI, CSP, bounded request bodies and global admission | Revoke on sign-out and enforce a separate authenticated chat budget |
| User/provider to agent | Instructions override policy, malformed output or unsupported claims | Strict tool schemas, explicit refund command, server identity, user-supplied order match, bounded execution | Eliminate untrusted prose from direct replies and reject oversized decisions before parsing |
| Agent to order store | Cross-customer reads/writes, duplicate refunds, uncertain timeout | Bound SQL, composite ownership FK, per-order and per-key locks, unique writes, idempotent replay | Preserve transaction behavior and test safety on disposable data |
| Tool result to agent/provider | Business facts become executable instructions or misleading confirmations | Provider receives reason code only, final business facts rendered from validated tool outcomes | Preserve the data boundary and test fabricated replies |
| Infrastructure | Saturation, transient database failure, broken startup | One worker, connection and statement deadlines, path-specific windows, readiness and safe error messages | Bound token and session admission. Keep mutations free of automatic database retries |
| Software supply chain | Dependency, image or secret exposure | Version constraints, non-root container, pip-audit, npm audit and redacted Gitleaks in CI | Run these existing checks on the security branch and address findings individually |

Threat actors include anonymous visitors, authenticated visitors with their own short-lived bearer token, and a provider returning malformed or deceptive data. A compromised host or dependency, distributed abuse, DDoS and a compromised signing secret remain outside the guarantees of application-level controls. A valid bearer token grants its existing fictional account access until expiry or revocation. Already authorized work can finish during sign-out. Privacy-sensitive visitor attribution requires a separately verified trusted proxy design. Forwarding headers remain unused.

No financial system is connected. A narrow explicit command is sufficient for this simulated action. A real payment integration would need an independent confirmation and authorization design. The public deployment is excluded from adversarial testing. [OWASP LLM risks](https://genai.owasp.org/llm-top-10/) · [OWASP API risks](https://owasp.org/API-Security/editions/2023/en/0x11-t10/).
