#!/bin/sh
# Build the image of the worker.

set -eu
# The context of the build is the root of the repository.
cd "$(dirname "$0")/../../.."

docker build --file containers/images/worker/Dockerfile \
    --tag benethos-officina-worker .
echo "The image benethos-officina-worker is ready."
