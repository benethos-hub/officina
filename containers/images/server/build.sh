#!/bin/sh
# Build the image of the server.

set -eu
# The context of the build is the root of the repository.
cd "$(dirname "$0")/../../.."

docker build --file containers/images/server/Dockerfile \
    --tag benethos-officina-server .
echo "The image benethos-officina-server is ready."
