#!/bin/sh
# Start the model gateway for development.

set -eu
cd "$(dirname "$0")"

if ! grep -q '[^[:space:]]' secrets/anthropic_api_key 2>/dev/null; then
    echo "Enter a key of the Claude API in secrets/anthropic_api_key first." >&2
    exit 1
fi

# The folder is closed to other users. The keys and the passwords are readable
# inside, because the users of the containers have other numbers.
chmod 700 secrets
# The key of the second provider is optional. Compose needs the file.
if [ ! -e secrets/hetzner_api_key ]; then
    : > secrets/hetzner_api_key
fi
for name in master client; do
    if [ ! -s "secrets/${name}_key" ]; then
        # An assignment stops the script when openssl fails. Inside of a text it
        # would not.
        key=$(openssl rand -hex 24)
        printf 'sk-%s\n' "$key" > "secrets/${name}_key"
    fi
done
for name in database admin; do
    if [ ! -s "secrets/${name}_password" ]; then
        openssl rand -hex 24 > "secrets/${name}_password"
    fi
done
chmod 644 secrets/*_key secrets/*_password

# What a worker reads from its environment to reach the gateway.
cat > secrets/worker.env <<END
OFFICINA_WORKER_GATEWAY_ADDRESS=http://127.0.0.1:44000
OFFICINA_WORKER_GATEWAY_KEY=$(cat secrets/client_key)
OFFICINA_WORKER_MODELS='{"default": {"way": "gateway", "name": "anthropic/haiku", "protocol": "anthropic", "model": "claude-haiku-5-5"}, "sonnet": {"way": "gateway", "name": "anthropic/sonnet", "protocol": "anthropic", "model": "claude-sonnet-5-6"}, "opus": {"way": "gateway", "name": "anthropic/opus", "protocol": "anthropic", "model": "claude-opus-5-6"}}'
END
chmod 600 secrets/worker.env

# A new container reads the keys anew.
docker compose up --detach --wait --force-recreate
docker compose exec -T gateway python /etc/litellm/add_client.py

echo "The gateway is ready. secrets/worker.env holds what a worker needs"
echo "to reach it."
