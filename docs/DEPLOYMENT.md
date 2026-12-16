# Private deployment runbook

Use Docker Engine with Compose v2+ on a private host, outbound package and pinned dataset access during build, adequate disk for training layers, and free loopback ports 8000/8080. Follow the root README to create a private signing secret. Keep the fake provider. Never publish these seeded accounts. Do not print interpolated Compose configuration.

## Default SQLite

Run `docker compose config --quiet`, then `docker compose up --build --wait --wait-timeout 150`. Check `docker compose ps` and `docker compose images`. The backend's multi-stage build leaves raw data and the training workspace outside runtime. The Python environment still includes scientific dependencies needed to load the model. Lockfiles constrain application dependencies. Base tags and OS packages can change, so record final image digests before promoting a build. CI lists image sizes and validates both profiles.

- Visit http://127.0.0.1:8080 and check http://127.0.0.1:8000/ready. Run `docker compose exec -T backend python - < scripts/smoke.py` in Bash or `Get-Content -Raw scripts/smoke.py | docker compose exec -T backend python -` in PowerShell. These checks issue no refunds.
- The backend validates configuration, applies version 1 and seeds missing rows on startup. The existing unversioned schema is adopted transactionally without replacing rows. A newer version aborts the seed command. SQLite serializes writers with BEGIN IMMEDIATE. Keep a single instance and a local persistent volume mounted at /var/lib/reliableai. Never share SQLite across hosts.
- Liveness is independent. Readiness requires loaded artifacts and an order query. Stop with `docker compose stop`. Uvicorn receives SIGTERM directly and has 15 seconds to finish requests inside a 25-second container grace period. Check for Application shutdown complete in backend logs. Verify readiness and repeat the smoke test after restart. For a write timeout, check status before retrying with the original key.

## Optional PostgreSQL 16

Use this when multiple workers need independent order writes. Use an empty, dedicated demo database only. The overlay uses a separate named volume and publishes no PostgreSQL port. In the ignored .env set RELIABLEAI_POSTGRES_PASSWORD to a separate random 32-byte hex value. Keep the original stack stopped while reusing its host ports. In a new terminal from the repository root run

```sh
docker compose -p reliableai-pg -f compose.yaml -f compose.postgres.yaml config --quiet
docker compose -p reliableai-pg -f compose.yaml -f compose.postgres.yaml up --build --wait --wait-timeout 150
```

Use the same project and file flags for every subsequent command. The overlay selects the optional psycopg driver and sets RELIABLEAI_DATABASE_URL. The inherited SQLite mount is unused. This starts a separate demo and never copies existing SQLite data. For a host install use `python -m pip install -c requirements.lock ".[dev,postgres]"` in backend and a private PostgreSQL URL. Never point seeding at a shared database.

One connection per transaction keeps the demo simple. The migration ledger and advisory locks serialize schema setup. At READ COMMITTED, writers lock order then request key before checking for replay, eligibility and ownership. Unrelated writes can proceed. Hash collisions serialize extra work. Unique order and key constraints and the composite ownership foreign key are final guards. The service account is a local bootstrap role. Before scaling, separate migrations and least-privilege runtime users, configure TLS and pooling, and test connection limits. The per-process rate limiter and counters are also local.

## Backup, restore rehearsal and rollback

Use a private directory on encrypted storage with restricted permissions. For SQLite choose a **new** filename for each step. For example in PowerShell on E:

```powershell
docker compose exec backend python -m reliable_ai.database.snapshot /var/lib/reliableai/reliable_ai_demo.sqlite3 /var/lib/reliableai/checkpoint-001.sqlite3
docker compose cp backend:/var/lib/reliableai/checkpoint-001.sqlite3 E:\Temp\checkpoint-001.sqlite3
python -m reliable_ai.database.snapshot E:\Temp\checkpoint-001.sqlite3 E:\Temp\restored-001.sqlite3
```

Use a fresh private backup location instead of Temp for long-term retention. Check the copy destination does not exist before Compose cp. The Python utility uses the SQLite online backup API, exclusive creation and integrity and foreign-key checks. Discard failed output from consideration. Test the new path in isolation and compare row counts and sample lookups before switching RELIABLEAI_DATABASE_PATH in the host or a Compose override. Preserve the original volume.

For PostgreSQL use `pg_dump -Fc -f NEW.dump reliableai` from an authenticated client and `pg_restore --exit-on-error --no-owner -d EMPTY_RESTORE_DB NEW.dump` into a separate empty database. Keep passwords outside shell history. Verify schema version, counts and ownership and replay behavior before changing connections. Quiesce writers during cutover. Roll back by returning to the previous image digest and compatible original store after accounting for intervening writes. Never downgrade a newer schema in place.

## Before any external access

Use a private network, managed secrets with rotation, verified TLS at ingress and to remote storage, restricted egress, real identity lifecycle and operator roles, central abuse controls and alerting, redacted logs, tested disaster recovery, and reviewed privacy and dataset licensing. Remove demo seeding and public demo credentials first. Hosted CI services are disposable. No cloud resources are provisioned by these commands.

For the separately configured recruiter demonstration, see [public deployment preparation](PUBLIC_DEPLOYMENT.md).
