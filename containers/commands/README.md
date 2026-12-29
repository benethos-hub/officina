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

## Tests

The variable `AGENT_XT_CONTAINER_TESTS` holds the name of the image for pytest. In
a POSIX shell:

```
export AGENT_XT_CONTAINER_TESTS=agent-xt-commands
uv run pytest --cov
```

A test that needs the image is skipped when the variable is not set. The tests
call the command `docker`, so they run where that command is. They remove every
container that they start.

Remove the image:

```
docker image rm agent-xt-commands
```
