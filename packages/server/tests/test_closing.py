"""The server hands out a task to close each copy whose agent is at its end."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.event_data import (
    BranchLeftData,
    BranchStoredData,
    CopyKeptData,
)
from benethos_officina_common.messaging.events import BranchLeft
from benethos_officina_common.messaging.tree import Accepted
from benethos_officina_common.messaging.turns import (
    CloseCopy,
    CopyClosed,
    NothingToDo,
    Task,
    Workplace,
)
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    RunState,
    StoredRuns,
)
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.events import Events
from given_messages import given

pytestmark = pytest.mark.parametrize("family", ["engineer"], indirect=True)
BRANCH = BranchStoredData(branch="work", commit="0a" * 20, origin=None, thread=None)


async def _new(tasks: Tasks, to_close: list[CloseCopy]) -> list[UUID]:
    """Publish what is stored and return the owners of the copies to close."""
    before = len(to_close)
    await tasks.publish()
    return [one.workplace.owner for one in to_close[before:]]


async def _child(family: Any, kind: str, by: UUID, *, begin: bool = True) -> UUID:
    call_id = f"call-{len(await family.agents())}"
    assert await family.spawn(call_id, kind, by=by) == Accepted()
    child: UUID = (await family.children())[-1]
    if begin:
        await family.begin(child)
    return child


@pytest.mark.parametrize("end", ["finish", "fail", "stop"])
async def test_the_end_of_an_agent_brings_a_task_to_close_its_copy(
    end: str,
    family: Any,
    runs: Runs,
    tasks: Tasks,
    to_close: list[CloseCopy],
    stored_runs: StoredRuns,
) -> None:
    assert await _new(tasks, to_close) == []
    if end == "stop":
        # It waits, so no worker has it.
        await family.ask(family.root)
        await family.wait("ask")
        await runs.stop(family.run_id)
        await runs.stop(family.run_id)
    else:
        await getattr(family, end)(family.root)
    assert await _new(tasks, to_close) == [family.root]
    (task,) = to_close
    assert task.run_id == family.run_id
    assert task.workplace == given(Workplace, owner=family.root, origin=None)
    # The run does not wait for it.
    state = (await stored_runs.run(family.run_id)).state
    assert state in {RunState.FINISHED, RunState.FAILED, RunState.STOPPED}


async def test_a_copy_that_a_worker_made_after_the_stop_is_closed_too(
    family: Any,
    runs: Runs,
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
) -> None:
    """The first task finds nothing, since a worker still makes the copy."""

    async def turn_comes_again() -> list[UUID]:
        assert await family.begin(family.root) == NothingToDo()
        await tasks.publish()
        return [one.workplace.owner for one in to_close]

    await runs.stop(family.run_id)
    # As long as one task is open there is no second one.
    assert await turn_comes_again() == [family.root]
    nothing = given(
        CopyClosed, task=to_close[0].id, owner=family.root, branch=None, kept=None
    )
    await closing.closed(nothing)
    assert await turn_comes_again() == [family.root] * 2
    assert await turn_comes_again() == [family.root] * 2
    (agent,) = await family.agents()
    assert agent.state == AgentState.STOPPED


async def test_a_branch_that_comes_later_is_stored_with_its_agent(
    family: Any,
    runs: Runs,
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
    stored_runs: StoredRuns,
) -> None:
    await runs.stop(family.run_id)
    await _new(tasks, to_close)
    closed = given(
        CopyClosed, task=to_close[0].id, owner=family.root, branch=BRANCH, kept=None
    )
    # The worker was lost before it could confirm the task, so it comes twice.
    for _ in range(2):
        await closing.closed(closed)
    (agent,) = await family.agents()
    assert (agent.state, agent.branch) == (AgentState.STOPPED, "work")
    events = await stored_runs.events(family.run_id, 0, 100)
    assert [(one.event.kind, one.event.seq) for one in events] == [("branch_stored", 1)]
    assert await _new(tasks, to_close) == []


async def test_a_branch_that_an_agent_did_not_merge_is_named_once(
    family: Any,
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
    events: Events,
    stored_runs: StoredRuns,
) -> None:
    left = [
        BranchLeftData(branch=name, commit="0a" * 20, origin=None)
        for name in ("one", "two")
    ]
    # The turn named the first one and was lost before it could remove the copy.
    await events.take(BranchLeft(**family._frame(family.root), data=left[0]))
    await family.finish(family.root)
    await _new(tasks, to_close)
    closed = CopyClosed(
        task=to_close[0].id,
        owner=family.root,
        branch=BRANCH,
        kept=None,
        left=tuple(left),
    )
    for _ in range(2):
        await closing.closed(closed)
    stored = [one.event for one in await stored_runs.events(family.run_id, 0, 100)]
    named = [one.data for one in stored if one.kind == "branch_left"]
    assert named == left
    assert [one.kind for one in stored][-3:] == [
        "agent_finished",
        "branch_stored",
        "branch_left",
    ]
    # Neither the agent nor its run has another branch because of them.
    (agent,) = await family.agents()
    run = await stored_runs.run(family.run_id)
    assert (agent.branch, run.branch) == ("work", "work")


async def test_a_copy_that_stays_in_its_folder_shows_in_the_events(
    family: Any,
    runs: Runs,
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
    stored_runs: StoredRuns,
) -> None:
    await runs.stop(family.run_id)
    await _new(tasks, to_close)
    kept = CopyKeptData(folder="one.closing")
    closed = given(
        CopyClosed, task=to_close[0].id, owner=family.root, branch=None, kept=kept
    )
    for _ in range(2):
        await closing.closed(closed)
    (stored,) = await stored_runs.events(family.run_id, 0, 100)
    assert (stored.event.kind, stored.event.data) == ("copy_kept", kept)


async def test_a_copy_is_closed_after_those_that_were_made_from_it(
    family: Any,
    runs: Runs,
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
) -> None:
    first = await _child(family, "engineer", family.root)
    second = await _child(family, "engineer", family.root)
    # This one works in the copy of its parent, and the last one made none yet.
    await _child(family, "change-reviewer", first)
    await _child(family, "engineer", second, begin=False)
    await runs.stop(family.run_id)
    assert set(await _new(tasks, to_close)) == {first, second}
    by_owner = {one.workplace.owner: one.id for one in to_close}
    await closing.closed(
        given(CopyClosed, task=by_owner[first], owner=first, branch=None, kept=None)
    )
    assert await _new(tasks, to_close) == []
    await closing.closed(
        given(CopyClosed, task=by_owner[second], owner=second, branch=None, kept=None)
    )
    assert await _new(tasks, to_close) == [family.root]


async def test_a_word_on_a_copy_that_nobody_asked_for_changes_nothing(
    family: Any,
    tasks: Tasks,
    published: list[Task],
    to_close: list[CloseCopy],
    closing: Closing,
) -> None:
    before = await family.agents()
    turn = published[-1].id
    for task, owner in ((uuid4(), family.root), (turn, family.root), (turn, uuid4())):
        await closing.closed(
            given(CopyClosed, task=task, owner=owner, branch=BRANCH, kept=None)
        )
    assert await family.agents() == before
    assert await _new(tasks, to_close) == []
