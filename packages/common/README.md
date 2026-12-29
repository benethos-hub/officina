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
| `tree` | what an agent asks of the others in its tree, and what comes back |
| `workflows` | what makes a workflow |
| `states` | the states of a run and of an agent |
| `api` | what the HTTP API of the server takes and sends |

The name of the package is a placeholder.
