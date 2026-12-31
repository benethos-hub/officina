#!/bin/sh
# Build the image of the sandbox, in which the shell commands of an agent run.

set -eu
cd "$(dirname "$0")"

docker build --tag benethos-officina-sandbox .
echo "The image benethos-officina-sandbox is ready."
