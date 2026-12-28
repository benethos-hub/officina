#!/bin/sh
# Runs inside the container. Hands the keys to LiteLLM as variables, which is
# the only way it reads them.

set -eu

ANTHROPIC_API_KEY=$(tr -d '[:space:]' < /run/secrets/anthropic_api_key)
LITELLM_MASTER_KEY=$(tr -d '[:space:]' < /run/secrets/master_key)
password=$(tr -d '[:space:]' < /run/secrets/database_password)
DATABASE_URL="postgresql://litellm:$password@database:5432/litellm" # pragma: allowlist secret
export ANTHROPIC_API_KEY LITELLM_MASTER_KEY DATABASE_URL

exec /app/docker/prod_entrypoint.sh "$@"
