#!/bin/sh
# Stop the model gateway for development. The keys stay.

set -eu
cd "$(dirname "$0")"

docker compose down
