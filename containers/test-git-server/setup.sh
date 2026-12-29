#!/bin/sh
# Make the Git server for the tests anew. Its old data is removed.

set -eu
cd "$(dirname "$0")"

# The folder is closed to other users.
mkdir -p secrets
chmod 700 secrets
if [ ! -s secrets/user_password ]; then
    openssl rand -hex 24 > secrets/user_password
fi
chmod 600 secrets/user_password

docker compose down --volumes
docker compose up --detach --wait

# The password goes in through the input, where no list of processes shows it.
docker compose exec -T git-server sh -c '
    read -r password
    forgejo admin user create --username trial --email trial@example.org \
        --password "$password" --must-change-password=false
' < secrets/user_password > /dev/null

python3 fill.py

echo "The server is ready. secrets/tests.env says how to connect."
