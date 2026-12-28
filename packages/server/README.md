# agent-xt-server

The command and control server of agent-xt. It receives what the agents
report, keeps it in PostgreSQL and offers it through an API.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The command `agent-xt-server` has two parts. `migrate` brings the database
to the newest revision of the tables. `serve` starts the server.

| Part | What it holds |
|---|---|
| `command` | the command |
| `service` | the whole server in one process |
| `settings` | the settings, read from environment variables |
| `runs` | what a run is and the rule for its state |
| `api` | the side that faces the web interface, over HTTP and WebSocket |
| `live` | what tells the open connections of the web interface about news |
| `messaging` | the side that faces the workers, over NATS |
| `storage` | the runs and their events in PostgreSQL |

`openapi.json` describes the API. After a change to the API the script
`scripts/write_openapi.py` writes it anew.

The name of the package is a placeholder.
