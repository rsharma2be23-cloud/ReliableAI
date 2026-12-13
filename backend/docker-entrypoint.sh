#!/bin/sh
set -eu

# Both seed commands are repeatable and preserve existing local database rows.
reliable-ai-seed-demo --database "$RELIABLEAI_DATABASE_PATH"
reliable-ai-seed-auth --database "$RELIABLEAI_DATABASE_PATH"

exec uvicorn reliable_ai.main:app --no-access-log --host 0.0.0.0 --port "${API_PORT:-8000}"
