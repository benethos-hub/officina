#!/bin/sh
# Make the NATS server for the tests anew. Its old data is removed.

set -eu
cd "$(dirname "$0")"

# The folder is closed to other users.
mkdir -p secrets
chmod 700 secrets
for user in worker server; do
    if [ ! -s "secrets/${user}_password" ]; then
        openssl rand -hex 24 > "secrets/${user}_password"
    fi
    chmod 600 "secrets/${user}_password"
done
worker=$(cat secrets/worker_password)
server=$(cat secrets/server_password)

cat > secrets/passwords.conf <<END
WORKER_PASSWORD: "$worker"
SERVER_PASSWORD: "$server"
END
chmod 600 secrets/passwords.conf

docker compose down --volumes
docker compose up --detach --wait

cat > secrets/tests.env <<END
NATS_ADDRESS=nats://127.0.0.1:44222
NATS_WORKER_USER=worker
NATS_WORKER_PASSWORD=$worker
NATS_SERVER_USER=server
NATS_SERVER_PASSWORD=$server
END
chmod 600 secrets/tests.env

echo "The server is ready. secrets/tests.env says how to connect."
