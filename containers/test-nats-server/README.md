# NATS for the tests

A server of NATS with JetStream that the tests use. NATS is a messaging
system. JetStream is the part of it that stores messages. The server holds
nothing that is worth keeping. It listens on port 44222 of the loopback
address, without TLS.

Docker with Compose and `openssl` are required. Set it up from the root of
the repository:

```
sh containers/test-nats-server/setup.sh
```

The script removes an earlier server with its data and starts a new one.
It creates the passwords in the folder `secrets`, which Git ignores. It
writes `secrets/tests.env`, which says how to connect.

The server has two users. `nats.conf` lists what each of them may do.

- `worker` publishes events and requests. It reads its replies and what the server
  tells the workers.
- `server` manages JetStream, reads the requests and answers them. It tells the
  workers which agents were stopped. Its own
  replies arrive under `_INBOX_SERVER`, so a client that connects as this
  user sets that prefix.

The variable `OFFICINA_NATS_TESTS` names the file for pytest. A path that
is not absolute counts from the root of the repository. In a POSIX shell:

```
export OFFICINA_NATS_TESTS=containers/test-nats-server/secrets/tests.env
uv run pytest --cov
```

A test that needs the server is skipped when the variable is not set. Each
test uses subjects with a random first token.

Remove the server and its data:

```
sh containers/test-nats-server/down.sh
```
