# PostgreSQL for the tests

A server of PostgreSQL that the tests use. It holds nothing that is worth
keeping. It listens on port 45432 of the loopback address.

Docker with Compose and `openssl` are required. Set it up from the root of
the repository:

```
sh containers/test-database/setup.sh
```

The script removes an earlier server with its data and starts a new one.
It creates a password in the folder `secrets`, which Git ignores. It writes
`secrets/tests.env`, which says how to connect.

The variable `AGENT_XT_POSTGRES_TESTS` names that file for pytest. A path
that is not absolute counts from the root of the repository. In a POSIX
shell:

```
export AGENT_XT_POSTGRES_TESTS=containers/test-database/secrets/tests.env
uv run pytest --cov
```

A test that needs the server is skipped when the variable is not set. A
test run creates a database with a random name and drops it at the end.

Remove the server and its data:

```
sh containers/test-database/down.sh
```
