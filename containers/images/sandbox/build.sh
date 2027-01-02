#!/bin/sh
# Build the image of the sandbox, in which the shell commands of an agent run.

set -eu
# The context of the build is the root of the repository.
cd "$(dirname "$0")/../../.."

docker build --file containers/images/sandbox/Dockerfile \
    --tag benethos-officina-sandbox .
echo "The image benethos-officina-sandbox is ready."
