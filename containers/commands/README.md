# The image for commands

An agent can run shell commands. Each of them runs in a container, and this is the
first image for it. It holds Git, Python and
[uv](https://docs.astral.sh/uv/), a tool that manages Python environments and
packages. A repository that needs other tools needs an image of its own.

Docker is required. Build the image from the root of the repository:

```
sh containers/commands/build.sh
```

The build reaches the registries of the two base images and the package servers of
Debian. Both base images are pinned by their digest. The version of Git is the one
that Debian offers at the time of the build.

The image does not run as root. It holds no credential.

A worker takes the image when the variable `AGENT_XT_WORKER_COMMAND_IMAGE` names
it. The [README of the repository](../../README.md) says how to start such a
worker. An image of your own needs the commands `sh`, `sleep`, `timeout`, `chmod`,
`dd` and `rm`, and Git. Its `sh` has to know the option `pipefail`.

A container of a worker carries the label `agent-xt=commands`. It goes with the
working copy that it was started for. This lists what is left when a worker was
lost for good:

```
docker ps --all --filter label=agent-xt=commands
```

## Tests

The variable `AGENT_XT_CONTAINER_TESTS` holds the name of the image for pytest. In
a POSIX shell:

```
export AGENT_XT_CONTAINER_TESTS=agent-xt-commands
uv run pytest --cov
```

A test that needs the image is skipped when the variable is not set. The tests
call the command `docker`, so they run where that command is. That has to be
Linux, and not as root. They remove every container that they start.

Remove the image:

```
docker image rm agent-xt-commands
```
