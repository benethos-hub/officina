# agent-xt-agents

The agents of agent-xt. They are built on
[Pydantic AI](https://github.com/pydantic/pydantic-ai), a Python framework
for agents on language models.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The package has no command at the moment. The one that ran a single agent is
gone. A worker that takes its tasks from the server is being built.

| Module | What it holds |
|---|---|
| `settings` | the settings of a worker, read from environment variables |
| `models` | turns the logical name of a model into a model |
| `connection` | the connection to the server over NATS, a messaging system |
| `files` | reads a file of the working directory |
| `agent` | the agent and its tool |
| `reporting` | runs the agent and turns its steps into events |

`connection` is the only module that imports the library of NATS. A worker is
the process that runs an agent.

The name of the package is a placeholder.
