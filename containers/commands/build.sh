#!/bin/sh
# Build the image in which the shell commands of an agent run.

set -eu
cd "$(dirname "$0")"

docker build --tag agent-xt-commands .
echo "The image agent-xt-commands is ready."
