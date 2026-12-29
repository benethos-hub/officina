# agent-xt-agents

The agents of agent-xt. They are built on
[Pydantic AI](https://github.com/pydantic/pydantic-ai), a Python framework
for agents on language models.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The command `agent-xt-agents work` starts a worker, the process that runs the
agents. It takes one task after another from the server, until a signal ends
it. A task that is at hand then goes to another worker.

The command turns off the banner of Pydantic AI and its daily check for
updates, because a worker is to reach only what its settings name.

| Module | What it holds |
|---|---|
| `command` | the command |
| `settings` | the settings of a worker, read from environment variables |
| `models` | turns the logical name of a model into a model |
| `connection` | the connection to the server over NATS, a messaging system |
| `files` | reads the files and lists the folders of the working directory |
| `agent` | builds an agent from its type |
| `turn` | works through one turn of an agent |
| `conversation` | stores each message between an agent and its model as a step |
| `tree` | asks the server to spawn an agent and to pass on a question or an answer |
| `reporting` | turns the steps into events |
| `worker` | takes the tasks and reports them as in progress |

`connection` is the only module that imports the library of NATS.

The name of the package is a placeholder.
