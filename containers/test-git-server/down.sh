#!/bin/sh
# Remove the Git server for the tests and its data.

set -eu
cd "$(dirname "$0")"

docker compose down --volumes
