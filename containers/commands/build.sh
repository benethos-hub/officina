#!/bin/sh
# Build the image in which the shell commands of an agent run.

set -eu
cd "$(dirname "$0")"

docker build --tag benethos-officina-commands .
echo "The image benethos-officina-commands is ready."
