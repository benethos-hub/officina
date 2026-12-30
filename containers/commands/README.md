# The image for commands

An agent can run shell commands. Each of them runs in a container, and this is the
first image for it. It holds Git, Python and
[uv](https://docs.astral.sh/uv/), a tool that manages Python environments and
packages. It also holds libraries for documents, tables and charts. A repository that
needs other tools needs an image of its own.

Docker is required. Build the image from the root of the repository:

```
sh containers/commands/build.sh
```

The build reaches the registries of the two base images, the package servers of Debian
and the package index of Python. Both base images are pinned by their digest. The
version of Git is the one that Debian offers at the time of the build.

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

A new build takes the place of the image with that name. A worker that runs takes it for
its next container, without a restart.

## The libraries

| Library | What for |
|---|---|
| python-docx 1.2.0 | writes and reads documents in the form `.docx` |
| openpyxl 3.1.5 | writes and reads tables in the form `.xlsx` |
| matplotlib 3.11.2 | draws charts as `.png`, `.svg` or `.pdf` |

- These were the newest versions at the package index of Python, `pypi.org`, on
  2026-12-30. With what they need they are 16 packages. `libraries.txt` holds each in a
  fixed version with its hashes, and the build takes nothing else.
- `openpyxl` calculates no formula. An office program does so when it opens the file.
- They belong to the Python of the image. The environment of a repository does not see
  them, so they do not stand in the place of a package that is missing there.
- The image has 658 megabytes with them and had 386 without, by the count of
  `docker image ls` on 2026-12-30. A container starts in the same time as before. The
  first chart in a container took about 0.8 seconds.
- `libraries.txt` was made for Linux on an x86 processor. For newer versions run this in
  the folder and build the image again:

```
uv pip compile --upgrade --generate-hashes --only-binary :all: --python-version 3.15 --python-platform x86_64-manylinux_2_28 --custom-compile-command "see README.md" libraries.in -o libraries.txt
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
