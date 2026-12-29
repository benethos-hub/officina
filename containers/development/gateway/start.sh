#!/bin/sh
# Runs inside the container. Hands the keys to LiteLLM as variables, which is
# the only way it reads them.

set -eu

ANTHROPIC_API_KEY=$(tr -d '[:space:]' < /run/secrets/anthropic_api_key)
# This one may be empty. The models that need it then refuse a request.
HETZNER_API_KEY=$(tr -d '[:space:]' < /run/secrets/hetzner_api_key)
LITELLM_MASTER_KEY=$(tr -d '[:space:]' < /run/secrets/master_key)
password=$(tr -d '[:space:]' < /run/secrets/database_password)
DATABASE_URL="postgresql://litellm:$password@database:5432/litellm" # pragma: allowlist secret
UI_PASSWORD=$(tr -d '[:space:]' < /run/secrets/admin_password)
export ANTHROPIC_API_KEY HETZNER_API_KEY LITELLM_MASTER_KEY DATABASE_URL UI_PASSWORD

# With an empty password anyone could log in to the admin pages.
if [ -z "$UI_PASSWORD" ]; then
    echo "The password for the admin pages is empty." >&2
    exit 1
fi

exec /app/docker/prod_entrypoint.sh "$@"
