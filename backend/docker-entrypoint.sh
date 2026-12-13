#!/bin/sh
set -eu

# Both seed commands are repeatable and preserve existing local database rows.
python -c 'from reliable_ai.auth.config import AuthSettings; from reliable_ai.agent.config import AgentSettings; from reliable_ai.api.settings import ApiSettings; AuthSettings.from_environment(); AgentSettings.from_environment(); ApiSettings.from_environment()'
reliable-ai-seed-demo
reliable-ai-seed-auth

exec uvicorn reliable_ai.main:app --timeout-graceful-shutdown 15 --no-access-log --host 0.0.0.0 --port "${API_PORT:-8000}"
