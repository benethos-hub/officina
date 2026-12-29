#!/bin/sh
# Start PostgreSQL and NATS for development. Data that is there stays.

set -eu
cd "$(dirname "$0")"

# The folder is closed to other users. The password of PostgreSQL is
# readable inside, because the user of the container has another number.
mkdir -p secrets
chmod 700 secrets
for name in postgres worker server; do
    if [ ! -s "secrets/${name}_password" ]; then
        openssl rand -hex 24 > "secrets/${name}_password"
    fi
    chmod 600 "secrets/${name}_password"
done
chmod 644 secrets/postgres_password
if [ ! -s secrets/credentials_key ]; then
    openssl rand -hex 32 > secrets/credentials_key
fi
chmod 600 secrets/credentials_key
postgres=$(cat secrets/postgres_password)
worker=$(cat secrets/worker_password)
server=$(cat secrets/server_password)

cat > secrets/passwords.conf <<END
WORKER_PASSWORD: "$worker"
SERVER_PASSWORD: "$server"
END

# What the server and a worker read from their environment.
database="postgresql://agent_xt:$postgres@127.0.0.1:45433/agent_xt" # pragma: allowlist secret
cat > secrets/server.env <<END
AGENT_XT_SERVER_DATABASE_URL=$database
AGENT_XT_SERVER_NATS_ADDRESS=nats://127.0.0.1:44223
AGENT_XT_SERVER_NATS_USER=server
AGENT_XT_SERVER_NATS_PASSWORD=$server
AGENT_XT_SERVER_CREDENTIALS_KEY_FILE=containers/development/server/secrets/credentials_key
END
cat > secrets/worker.env <<END
AGENT_XT_WORKER_NATS_ADDRESS=nats://127.0.0.1:44223
AGENT_XT_WORKER_NATS_USER=worker
AGENT_XT_WORKER_NATS_PASSWORD=$worker
END
chmod 600 secrets/passwords.conf secrets/server.env secrets/worker.env

docker compose up --detach --wait

echo "PostgreSQL and NATS are ready. secrets/server.env and"
echo "secrets/worker.env hold the settings of the server and of a worker."
