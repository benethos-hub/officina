#!/bin/sh
# Make the PostgreSQL server for the tests anew. Its old data is removed.

set -eu
cd "$(dirname "$0")"

# The folder is closed to other users. The password file inside is
# readable, because the user of the container has another number.
mkdir -p secrets
chmod 700 secrets
if [ ! -s secrets/postgres_password ]; then
    openssl rand -hex 24 > secrets/postgres_password
fi
chmod 644 secrets/postgres_password

docker compose down --volumes
docker compose up --detach --wait

password=$(cat secrets/postgres_password)
cat > secrets/tests.env <<END
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=45432
POSTGRES_USER=agent_xt_tests
POSTGRES_PASSWORD=$password
END
chmod 600 secrets/tests.env

echo "The server is ready. secrets/tests.env says how to connect."
