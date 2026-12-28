#!/bin/sh
# Stop the model gateway for development. The keys and the
# count of what was spent stay.

set -eu
cd "$(dirname "$0")"

docker compose down
