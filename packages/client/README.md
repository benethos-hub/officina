# agent-xt-client

The Python client of the HTTP API of the server of agent-xt.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it and says how to start
the server.

The class `Client` has one method for each request of the API:

| Method | What it does |
|---|---|
| `enter_project` | enters a project |
| `projects`, `project` | read every project or one of them |
| `change_project` | changes the description, the instructions or the settings of a project |
| `start_run` | starts a run for a task |
| `runs`, `run` | read every run or one of them |
| `agents` | reads the agents of a run with their state and their tokens |
| `events` | reads what the agents of a run reported, page by page |
| `stop_run` | stops a run |
| `answer_agent` | answers the question of the first agent of a run |
| `decide_on_command` | allows or refuses a command that waits for a person |

```python
import asyncio

from agent_xt_client import Client


async def main() -> None:
    async with Client("http://127.0.0.1:8400") as client:
        run = await client.start_run("Read IDEAS.md and say what it is about.")
        print(run.id, run.state)


asyncio.run(main())
```

A method that fails raises `RefusedError`, with the reason that the server gave,
or `ServerAwayError`. Both are a `ServerError`.

The answers are the models of the module `agent_xt_common.api`. The client does
not follow a run live. For that the server has a WebSocket, which the web
interface uses.

The name of the package is a placeholder.
