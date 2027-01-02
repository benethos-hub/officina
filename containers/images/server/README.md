# The image of the server

The server of Officina in a container. The image holds the server, what it needs, the
built pages of the [web interface](../../../packages/frontend/README.md) and the folder
[`config`](../../../config/README.md) with the agent types, workflows, checks and skills.
It holds no source and no tool of the build, and it runs as the user 10001.

One container serves both. The page opens at the address of the server, and the API lies
below `/api` there.

Docker is required. Build the image from the root of the repository:

```
sh containers/images/server/build.sh
```

The build reaches the registries of the three base images, the package index of Python and
the registry of npm. Each base image is pinned by its digest, and the packages are those of
the lock files `uv.lock` and `packages/frontend/package-lock.json`.

One stage builds the pages with Node. No package runs a script of its own while it is
installed there. The image takes the built files from that stage and nothing else.

The licences of the packages in the pages are in `/app/pages/.vite/license.md`. The build of
the pages writes that file. The server hands it out at `/.vite/license.md`, as every file of
that folder.

## Settings

The server needs a PostgreSQL and a NATS with JetStream. The rights that its user needs
in NATS are those in [`nats.conf`](../../development/server/nats.conf) for development.
Every setting comes from the environment at the start. The image holds no password and no
key.

| Variable | What it holds |
|---|---|
| `OFFICINA_SERVER_DATABASE_URL` | the database, as `postgresql://user:pass@host:5432/name` |
| `OFFICINA_SERVER_NATS_ADDRESS` | NATS, as `nats://host:4222` |
| `OFFICINA_SERVER_NATS_USER` | the user of the server there |
| `OFFICINA_SERVER_NATS_PASSWORD` | the password of that user |
| `OFFICINA_SERVER_PUBLIC_ADDRESS` | the address of the page, such as `http://127.0.0.1:8400` |

Inside a container the server listens on every address, so it asks for the public address.
It speaks no TLS. The [README of the server](../../../packages/server/README.md#when-another-machine-reaches-the-server)
says what an address for other machines needs. It also names the other settings.

Inside a container `127.0.0.1` is the container itself. So name the database and NATS by
an address that the container reaches, such as a name in a network of Docker.

The image sets `OFFICINA_SERVER_PAGES_FOLDER` itself. With an empty value for it the server
answers its API alone. The README of the server says
[what it hands out](../../../packages/server/README.md#the-pages-of-the-web-interface).

Put the variables into a file that Git does not keep, such as `server.env`. Docker takes
each line as it stands, so a value stands without quotes.

## Run

Bring the database to the newest tables first. Then start the server and make the first
administrator:

```
docker run --rm --env-file server.env benethos-officina-server migrate
docker run -d --env-file server.env -p 127.0.0.1:8400:8400 benethos-officina-server
docker run --rm --env-file server.env benethos-officina-server users create-admin <name>
```

Add `--network <name>` when the database and NATS are in a network of Docker.

The page then opens at the public address, here <http://127.0.0.1:8400>. The last of the
three lines prints a password that holds for one sign-in. The page opens under the name
`localhost` with the same port too. A browser takes a passkey there, and none under an
address in numbers.

`OFFICINA_SERVER_PORT` changes the port inside the container. The name of the cookie holds
that port, since a browser does not keep the cookies of two ports apart. So when two
servers run on one machine, give each a port of its own inside and publish it under the
same number. Otherwise a sign-in at one of them ends the session at the other.

Docker asks `GET /api/session` to see whether the server is well. This request needs no
sign-in and reads the database.

## Own agent types

A folder that is mounted on `/app/config` takes the place of the one in the image:

```
-v /path/to/config:/app/config:ro
```

A file for a setting, such as the key for `OFFICINA_SERVER_CREDENTIALS_KEY_FILE`, is
mounted too. The user 10001 has to be able to read it.

## Remove

```
docker image rm benethos-officina-server
```
