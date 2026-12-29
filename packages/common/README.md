# agent-xt-common

What the other packages of agent-xt share.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

| Module | What it holds |
|---|---|
| `texts` | texts and names of a bounded length |
| `events` | the events an agent reports, and their form as a message |
| `subjects` | the subjects of NATS that a worker and the server use |
| `messages` | what the messages below have in common |
| `agent_types` | what makes an agent of a type |
| `turns` | the task for a worker, the requests of a turn and their answers |

The name of the package is a placeholder.
