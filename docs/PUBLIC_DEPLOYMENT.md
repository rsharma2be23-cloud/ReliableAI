# Public recruiter demo on Render and Neon

Phase 26A prepares deployment. Provisioning, credentials and sharing the public URL require a separate go-ahead.

## Architecture and cost

Use one Render Docker web service for the compiled React site and same-origin FastAPI. Render terminates HTTPS and forwards to one non-root Uvicorn worker on PORT. Neon provides a dedicated PostgreSQL database. Local Compose and its private seeded demo remain separate. The public image builds the pinned TF-IDF classifier from the checksum-checked Bitext source once during build. It includes only the runtime environment, model and compiled site. The model loads once per process. Rebuilds depend on public registry, package and dataset access. The lockfiles fix application versions, while base image tags can move.

| Provider | Free limits and tradeoffs |
|---|---|
| Render Hobby with one Free web service | 0.1 CPU, 512 MB RAM, one instance. Workspace shares 750 free instance hours, 5 GB outbound transfer and 500 pipeline minutes per month. Sleeps after 15 minutes without incoming traffic, and wake-up can take about a minute. Free disk is ephemeral. No persistent disk or pre-deploy command. Builds need the Dockerfile, public image pulls and outbound build downloads. Additional bandwidth or build usage can cost money with payment enabled. Use a workspace with zero spend and no payment method. |
| Neon Free | 100 CU-hours and 5 GB public network transfer per project per month. Up to 2 CU, 1 GB database storage per project and 20 GB account total. Compute sleeps after five idle minutes. Free quotas can suspend compute or block writes. Direct connection limit varies with compute. Use SHOW max_connections in the Neon SQL editor to confirm. The pooled endpoint can accept up to 10,000 clients but this design uses short direct transactions, bounded worker concurrency and no idle connection pool. |
| GitHub Actions | Standard GitHub-hosted runners in the public repository are free. The image workflow uses one standard Ubuntu runner, a 15-minute timeout and no uploaded artifacts. Larger runners are billed, and private repository compute and storage have separate quotas. |

Official references checked 2026-12-16. [Render instance sizes](https://render.com/docs/compute-plans) · [Free Web Services](https://render.com/docs/free) · [Bandwidth](https://render.com/docs/outbound-bandwidth) · [Build minutes](https://render.com/docs/build-pipeline) · [Docker configuration](https://render.com/docs/docker) · [Neon Free limits](https://neon.com/docs/introduction/plans) · [Neon connections](https://neon.com/docs/connect/connection-pooling) · [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

This fits a low-traffic portfolio demo. Both cold starts, initial build time and concurrent response latency need hosted measurement. Keep monitoring manual. Avoid periodic external warm-up requests, which consume compute and can hide cold starts. Render can suspend a Free service for unusually high outbound traffic.

## Account setup after authorization

1. Verify the GitHub repository is public and the deployment branch is visible. Authorize Render's GitHub integration for ReliableAI only. Use the Render Hobby workspace with no card or paid subscription. Set monthly spend limits to zero wherever offered. Confirm Free compute, zero estimated charges and previews off. Stop before creation if billing protection or Free eligibility cannot be confirmed.
2. In Neon create one Free project in the closest region to the chosen Render service. Create an empty database named `reliableai_public` with a dedicated role that owns that database and can create tables in its schema. Do not import local data. Use the Connect dialog to select this role and database and turn connection pooling off. Copy the direct URL into Render's secret environment entry. The app requires a Neon hostname, TLS certificate and hostname verification (`verify-full`) and SCRAM channel binding. Review the [Neon connection guidance](https://neon.com/docs/connect/connect-securely).
3. Generate an independent signing secret. In a private PowerShell session on E: you can copy 32 random bytes as hex without echoing the value.

   ```powershell
   [Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32)) | Set-Clipboard
   ```

   Paste directly into Render and clear the clipboard with `Set-Clipboard -Value 'cleared'`. Keep clipboard history disabled for this operation or use a password manager to transfer the value.

## Render Dashboard

Choose **New → Web Service → Existing GitHub repository**. Configure:

| Setting | Value |
|---|---|
| Branch | `deploy/phase26-public-demo` |
| Runtime and instance | Docker, Free |
| Root directory and Docker build context | Repository root, `.` |
| Dockerfile path | `./Dockerfile.render` |
| Docker Command | Leave blank to use the image command |
| Health check path | `/health` |
| Auto deploy / PR previews | Off |
| Disk, custom domains, paid add-ons | None |

Add only these secret entries before the first deploy.

| Environment variable | Value |
|---|---|
| `RELIABLEAI_DATABASE_URL` | The dedicated direct Neon PostgreSQL URL |
| `RELIABLEAI_AUTH_SECRET` | Independent random session signing secret |

Render supplies `PORT` to the container. Leave model paths and frontend variables at their image defaults. Supply neither provider credentials nor local credentials. The public entry point fixes fake provider mode and 15-minute access tokens. Deployment starts with a transactional schema initialization under PostgreSQL advisory locks. It creates the legacy business schema and an additive public session table, then verifies model loading before accepting traffic. Startup does not seed local demo accounts.

Use the built-in `onrender.com` HTTPS address. Render probes `/health` for process liveness. Manually verify `/ready` for model and database connectivity, including after idle. A liveness probe deliberately avoids keeping Neon awake. Readiness returns 503 during a database failure and is separately limited to 12 requests per minute. Retry manually after cold start. [Render health semantics](https://render.com/docs/health-checks).

## Recruiter smoke test and controls

1. Open the HTTPS landing page. Confirm the public deterministic label and load the site and assets. Use the Start demo button. Confirm a fictional order ID appears and the current-user endpoint accepts the session token.
2. Track the order, check refund eligibility and request a simulated refund. Replay the exact same idempotency key to verify a replay. A second request with a fresh key should report an already-refunded order. Start another session and verify both order lookup and refund against the first order are denied.
3. Verify unauthenticated chat returns 401, local password login and API docs return 404, and model prediction and aggregate metrics respond. Inspect sanitized route, timing and status logs. Avoid recording bearer tokens or raw requests.
4. Test an idle wake-up and note Render and Neon usage and memory in both dashboards. Validate enough headroom under 512 MB and 0.1 CPU before sharing widely.

Each visitor receives a server-issued signed identity and one fictional order. Order and refund ownership checks use that verified identity. Refund keys are scoped to the visitor. The browser stores the bearer token in sessionStorage and clears it on sign-out. The token remains valid until expiry, so sign out on shared machines. The backend removes expired sessions and their fictional rows when a new session starts, after a short grace period. Starting again gives fresh data. There is no public reset of someone else's records. Registration is capped at 128 sessions, including the grace window.

Same-origin routing requires no CORS allowlist. Cross-site browser API calls are rejected, and the app sets a restrictive Content Security Policy. Uvicorn limits accepted concurrency, uses one worker and skips proxy headers and raw access logs. The app limits API requests to 120/minute and login/session issuance to 12/minute per process, checks payload size and timeout, and returns safe database errors. These global limits can temporarily affect all visitors. The in-memory limit resets with the process. Login, order queries and tools are backed by the existing two-second connection/statement budgets and bounded request execution. The environment is approved for fictional data only. There are no actual payment credentials or external payment operations.

## Rollback and recovery

Keep manual deployment enabled and record the last successful public image digest or Git SHA. In Render's Events, roll back to that public release where supported, or manually deploy its known-good commit. Avoid deploying a private-mode image on a public hostname. Keep the dedicated PostgreSQL database. The migration adds a table and is repeatable. Avoid a destructive schema downgrade. If hosting or database quotas run out, pause or suspend the Web Service and wait for reset. Never enable billing to resume it. Rotate signing secrets or Neon role credentials in the dashboard if exposed, redeploy, and recheck both endpoints. Rotation invalidates old tokens. Keep local and research checkout resources separate.
