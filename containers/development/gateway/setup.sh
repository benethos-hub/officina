#!/bin/sh
# Start the model gateway for development.

set -eu
cd "$(dirname "$0")"

if ! grep -q '[^[:space:]]' secrets/anthropic_api_key 2>/dev/null; then
    echo "Enter a key of the Claude API in secrets/anthropic_api_key first." >&2
    exit 1
fi

# The folder is closed to other users. Both keys are readable inside,
# because the user of the container has another number.
chmod 700 secrets
if [ ! -s secrets/client_key ]; then
    echo "sk-$(openssl rand -hex 24)" > secrets/client_key
fi
chmod 644 secrets/anthropic_api_key secrets/client_key

# What a worker reads from its environment to reach the gateway.
cat > secrets/worker.env <<END
AGENT_XT_WORKER_GATEWAY_ADDRESS=http://127.0.0.1:44000
AGENT_XT_WORKER_GATEWAY_KEY=$(cat secrets/client_key)
AGENT_XT_WORKER_MODELS='{"default": {"way": "gateway", "name": "sonnet"}}'
END
chmod 600 secrets/worker.env

# A new container reads the keys anew.
docker compose up --detach --wait --force-recreate

echo "The gateway is ready. secrets/worker.env holds what a worker needs"
echo "to reach it."
