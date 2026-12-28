#!/bin/sh
# Stop PostgreSQL and NATS for development. Their data stays.

set -eu
cd "$(dirname "$0")"

docker compose down
