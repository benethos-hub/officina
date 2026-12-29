# agent-xt-server

The command and control server of agent-xt. It receives what the agents
report, keeps it in PostgreSQL and offers it through an API.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The command `agent-xt-server` has two parts. `migrate` brings the database
to the newest revision of the tables. `serve` starts the server.

The server has three layers. The top one has two folders, one for each side
it faces.

| Layer | Folder | What it does | What it must not know |
|---|---|---|---|
| top | `web` | takes HTTP and WebSocket in and out | SQL, NATS |
| top | `intake` | takes the events of the workers in and answers their requests | HTTP, SQL |
| middle | `domain` | decides what an event means for an agent and its run, when a turn begins and what is passed on as news | HTTP, SQL, NATS |
| bottom | `data` | reads and writes PostgreSQL and the streams of NATS | HTTP, and any rule |

- `web` and `intake` call `domain`, and `domain` calls `data`. Nothing
  calls upwards.
- `intake` uses the parts of `data` that speak NATS directly.
- A decision that needs several writes opens one transaction of `data` and
  calls its reads and writes inside.

The test `tests/test_layers.py` holds these rules.

Three modules stand above the layers: `command` holds the command,
`service` connects the parts to one process, and `settings` reads the
settings from environment variables.

The agent types and the workflows are files. The server reads them at its start
from the folders `agent-types` and `workflows` below the folder that
`AGENT_XT_SERVER_CONFIG_FOLDER` names. The
[README of the folder `config`](../../config/README.md) describes them. A file
that is wrong stops the start with a sentence that names it.

`openapi.json` describes the API. After a change to the API the script
`scripts/write_openapi.py` writes it anew. The models of the API are in the module
`agent_xt_common.api`, because the Python client uses them too.

The name of the package is a placeholder.
