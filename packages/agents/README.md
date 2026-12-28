# agent-xt-agents

The agents of agent-xt. They are built on
[Pydantic AI](https://github.com/pydantic/pydantic-ai), a Python framework
for agents on language models.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The command `agent-xt-agents run` starts one agent on a task. It prints the
id of the run.

The command turns off the banner of Pydantic AI and its daily check for
updates, because a worker is to reach only what its settings name.

| Module | What it holds |
|---|---|
| `command` | the command |
| `settings` | the settings of a worker, read from environment variables |
| `models` | turns the logical name of a model into a model |
| `files` | reads a file of the working directory |
| `agent` | the agent and its tool |
| `reporting` | runs the agent and turns its steps into events |

A worker is the process that runs an agent.

The name of the package is a placeholder.
