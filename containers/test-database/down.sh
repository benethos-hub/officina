#!/bin/sh
# Remove the PostgreSQL server for the tests and its data.

set -eu
cd "$(dirname "$0")"

docker compose down --volumes
