#!/bin/sh
# Runs inside the container. Hands the keys to LiteLLM as variables, which is
# the only way it reads them.

set -eu

ANTHROPIC_API_KEY=$(tr -d '[:space:]' < /run/secrets/anthropic_api_key)
LITELLM_MASTER_KEY=$(tr -d '[:space:]' < /run/secrets/client_key)
export ANTHROPIC_API_KEY LITELLM_MASTER_KEY

exec /app/docker/prod_entrypoint.sh "$@"
