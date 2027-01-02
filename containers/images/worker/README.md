# The image of the worker

The worker of Officina in a container. The image holds the worker, what it needs and Git.
It holds no source and no tool of the build, and it runs as the user 10001.

## What a worker in a container cannot do

**A worker in a container starts no sandbox today.** A worker starts its sandboxes with
Docker. The image holds no Docker, and the container gets no access to the Docker of the
machine. So such a worker

- runs no command of an agent,
- reads text files alone, and no PDF, Word document, Excel table or picture,
- fetches no source code behind a link.

A worker that needs one of these runs without a container, as the
[README of the repository](../../../README.md) says.

## What it does

It takes tasks of chats and of projects. With the options `--repositories` and `--copies`
it also works on the files and repositories of projects.

The Git in the image is 2.47, as Debian trixie brings it. The
[README of the worker](../../../packages/worker/README.md#workplaces-and-working-copies)
names Git 2.48 for the copy of an agent below another one, which an old history can keep
from being made.

## Build

Docker is required. Build the image from the root of the repository:

```
sh containers/images/worker/build.sh
```

The build reaches the registries of the two base images, the package servers of Debian and
the package index of Python. Both base images are pinned by their digest, and the packages
are those of the lock file. The version of Git is the one that Debian offers at the time
of the build. Git is under the GPL, version 2.

## Settings

Every setting comes from the environment at the start. The image holds no password and no
key. A worker needs `OFFICINA_WORKER_NATS_ADDRESS`, `OFFICINA_WORKER_NATS_USER`,
`OFFICINA_WORKER_NATS_PASSWORD`, `OFFICINA_WORKER_MODELS` and what its models need to be
reached. The [README of the worker](../../../packages/worker/README.md#models) names them.

Inside a container `127.0.0.1` is the container itself. So name NATS and the gateway by an
address that the container reaches, such as a name in a network of Docker.

Put the variables into a file that Git does not keep, such as `worker.env`. Docker takes
each line as it stands. So a value stands without quotes, also the JSON of the models.

## Run

For chats, and projects without a repository:

```
docker run -d --env-file worker.env benethos-officina-worker
```

For the files and repositories of projects as well:

```
docker run -d --env-file worker.env -v officina-worker:/data benethos-officina-worker \
    work --repositories /data/repositories --copies /data/copies
```

The repositories of the projects lie in the volume then and stay when the container is
gone. Add `--network <name>` when NATS is in a network of Docker.

## Remove

```
docker image rm benethos-officina-worker
```
