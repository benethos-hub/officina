"""A turn that the server cannot begin holds no run up without a word."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.events import AgentFailed
from benethos_officina_common.messaging.turns import (
    BeginTurn,
    Briefing,
    NothingToDo,
    Task,
)
from benethos_officina_common.states import HeldFor
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    RunState,
    StoredRuns,
)
from benethos_officina_server.domain.turns import turns as module
from benethos_officina_server.domain.turns.turns import Turns

Start = Callable[..., Awaitable[Task]]


async def _broken(*_: Any) -> None:
    raise KeyError("private words")


@pytest.fixture
def breaks(monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    """Let the server fail while it writes a briefing."""
    return lambda: monkeypatch.setattr(module, "given_from_memory", _broken)


async def _fail_to_begin(turns: Turns, task: Task, times: int = 3) -> None:
    # A worker sends the same request again when it got no answer.
    request = BeginTurn(id=uuid4(), task=task)
    for _ in range(times):
        with pytest.raises(KeyError):
            await turns.begin(request)


async def test_the_agent_fails_at_the_third_time(
    start: Start, turns: Turns, stored_runs: StoredRuns, breaks: Callable[[], None]
) -> None:
    task = await start()
    breaks()
    await _fail_to_begin(turns, task, 2)
    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.turn, agent.lost_turns) == (AgentState.READY, 0, 2)
    await _fail_to_begin(turns, task, 1)
    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.turn_open) == (AgentState.FAILED, False)
    assert (await stored_runs.run(task.run_id)).state == RunState.FAILED
    (last,) = await stored_runs.events(task.run_id, after=0, limit=10)
    assert isinstance(last.event, AgentFailed)
    assert (last.event.turn, last.event.data.error) == (1, "TurnNotBegun")
    said = last.event.data.message.text
    assert "The server could not begin the turn" in said
    assert "KeyError" in said
    assert "private" not in said
    # The worker asks once more and lets the task go.
    again = BeginTurn(id=uuid4(), task=task)
    assert await turns.begin(again) == NothingToDo()


async def test_an_error_that_passes_does_not_fail_the_agent(
    start: Start, turns: Turns, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = await start()
    with monkeypatch.context() as broken:
        broken.setattr(module, "given_from_memory", _broken)
        await _fail_to_begin(turns, task, 2)
    briefing = await turns.begin(BeginTurn(id=uuid4(), task=task))
    assert isinstance(briefing, Briefing)
    assert (briefing.turn, briefing.went_on) == (1, None)


async def test_nothing_is_counted_while_the_database_is_away(
    start: Start,
    turns: Turns,
    stored_runs: StoredRuns,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Away:
        def transaction(self) -> None:
            raise ConnectionError

    task = await start()
    with monkeypatch.context() as broken:
        broken.setattr(turns, "_database", Away())
        for _ in range(5):
            with pytest.raises(ConnectionError):
                await turns.begin(BeginTurn(id=uuid4(), task=task))
    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.lost_turns) == (AgentState.READY, 0)


async def test_the_console_says_why_its_run_failed(
    project: Any,
    threads: Threads,
    turns: Turns,
    published: list[Task],
    tasks: Any,
    breaks: Callable[[], None],
) -> None:
    run_id = await threads.enter(project.console, "Two gates, please.")
    behind = await threads.enter(project.console, "And a third one.")
    await tasks.publish()
    (task,) = [one for one in published if one.run_id == run_id]
    breaks()
    await _fail_to_begin(turns, task)
    runs = {one.id: one for one in await threads.runs(project.console)}
    failure = runs[run_id].failure
    assert failure is not None
    assert failure.error == "TurnNotBegun"
    assert "KeyError" in failure.message
    # The line is held as after any run that failed.
    assert runs[behind].state == RunState.WAITING
    console = await threads.one(project.console)
    assert (console.held_by, console.held_for) == (run_id, HeldFor.FAILURE)
