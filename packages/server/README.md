# agent-xt-server

The command and control server of agent-xt. It receives what the agents
report, keeps it in PostgreSQL and offers it through an API.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

| Part | What it holds |
|---|---|
| `settings` | the settings, read from environment variables |
| `runs` | what a run is and the rule for its state |
| `messaging` | the side that faces the workers, over NATS |
| `storage` | the runs and their events in PostgreSQL |

The name of the package is a placeholder.
