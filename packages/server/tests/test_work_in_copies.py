"""Whoever needs the work of an agent waits until its copy is closed."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.events import (
    BranchStored,
    BranchStoredData,
    CopyKeptData,
)
from benethos_officina_common.messaging.turns import (
    Briefing,
    CloseCopy,
    CopyClosed,
    Task,
)
from benethos_officina_common.states import AgentState, RunState
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.events import Events
from given_messages import given

OPENED, WAITING = RunState.OPENED, RunState.WAITING
FINISHED, FAILED = RunState.FINISHED, RunState.FAILED
ONE = "0a" * 20

Close = Callable[..., Awaitable[None]]
Store = Callable[[Any, UUID, str], Awaitable[None]]
States = Callable[[UUID], Awaitable[list[RunState]]]
Work = Callable[[UUID], Awaitable[Any]]

with_a_copy = pytest.mark.parametrize("family", ["engineer"], indirect=True)


@pytest.fixture
def close(tasks: Tasks, to_close: list[CloseCopy], closing: Closing) -> Close:
    """Close the copy of an agent as a worker does, with or without a branch."""

    async def close(owner: UUID, branch: str | None = None, **other: Any) -> None:
        await tasks.publish()
        (task,) = [one for one in to_close if one.workplace.owner == owner]
        stored = None
        if branch is not None:
            origin = task.workplace.origin
            stored = BranchStoredData(
                branch=branch, commit=ONE, origin=origin, thread=None
            )
        fields = {"branch": stored, "kept": None} | other
        await closing.closed(given(CopyClosed, task=task.id, owner=owner, **fields))

    return close


@pytest.fixture
def store(events: Events) -> Store:
    """Report a branch in the last turn of an agent, before its copy is closed."""

    async def store(family: Any, agent_id: UUID, branch: str) -> None:
        (agent,) = [one for one in await family.agents() if one.id == agent_id]
        data = BranchStoredData(
            branch=branch, commit=ONE, origin=agent.workplace.origin, thread=None
        )
        await events.take(BranchStored(**family._frame(agent_id), data=data))

    return store


async def _spawn(family: Any, call_id: str, by: UUID, kind: str = "engineer") -> UUID:
    """Let an agent wait for one below it, which begins."""
    await family.spawn(call_id, kind, by=by)
    await family.wait(call_id, agent_id=by)
    child: UUID = (await family.children())[-1]
    await family.begin(child)
    return child


async def _results(family: Any, agent_id: UUID) -> list[tuple[str, str]]:
    briefing = await family.begin(agent_id)
    assert isinstance(briefing, Briefing)
    assert briefing.results is not None
    return [(one.outcome, one.text) for one in briefing.results.results]


@with_a_copy
@pytest.mark.parametrize(
    ("end", "outcome", "text"),
    [("finish", "finished", "done"), ("fail", "failed", "Error: broken")],
)
async def test_a_result_names_the_branch_that_came_out_at_the_closing(
    end: str, outcome: str, text: str, family: Any, close: Close
) -> None:
    child = await _spawn(family, "a", family.root)
    await getattr(family, end)(child)
    assert await family.state() == AgentState.WAITING
    await close(child, "work")
    named = f"Its work is stored in the branch work.\n\n{text}"
    assert await _results(family, family.root) == [(outcome, named)]


@with_a_copy
async def test_a_result_whose_branch_is_known_waits_for_nothing(
    family: Any, close: Close, store: Store
) -> None:
    child = await _spawn(family, "a", family.root)
    await store(family, child, "work")
    await family.finish(child)
    assert await family.state() == AgentState.READY
    await family.begin(family.root)
    # The task to close the copy brings nothing new.
    await close(child)
    assert await family.new_tasks() == set()


@with_a_copy
async def test_a_result_of_one_in_the_copy_above_waits_for_nothing(family: Any) -> None:
    reviewer = await _spawn(family, "a", family.root, "change-reviewer")
    await family.fail(reviewer)
    assert await family.state() == AgentState.READY


@with_a_copy
async def test_a_copy_that_cannot_be_closed_holds_no_result_back(
    family: Any, close: Close
) -> None:
    child = await _spawn(family, "a", family.root)
    await family.fail(child)
    await close(child, kept=CopyKeptData(folder="one.closing"))
    assert await _results(family, family.root) == [("failed", "Error: broken")]


@with_a_copy
async def test_a_copy_below_another_one_is_closed_before_the_result_goes_up(
    family: Any, close: Close
) -> None:
    lead = await _spawn(family, "a", family.root)
    below = await _spawn(family, "b", lead)
    await family.ask(below)
    await family.wait("ask", agent_id=below)
    # It ends without an answer. So it could not store its own work either.
    await family.begin(lead)
    await family.finish(lead)
    assert await family.state(below) == AgentState.STOPPED
    await close(below, "half")
    assert await family.state() == AgentState.WAITING
    await close(lead, "work")
    ((_, text),) = await _results(family, family.root)
    assert text.startswith("Its work is stored in the branch work.\n")


@with_a_copy
@pytest.mark.parametrize("failed", [True, False])
async def test_a_run_that_was_stopped_goes_on_with_no_result(
    failed: bool, family: Any, close: Close, runs: Runs
) -> None:
    child = await _spawn(family, "a", family.root)
    if failed:
        await family.fail(child)
    await runs.stop(family.run_id)
    await close(child, "half")
    await close(family.root, "rest")
    assert await family.new_tasks() == set()
    assert await family.state() == AgentState.STOPPED


@pytest.fixture
async def project(projects: Projects) -> UUID:
    """A project whose threads work one after another."""
    return (await projects.enter("parking", "Parking", threads_at_work=1)).id


@pytest.fixture
async def thread(project: UUID, threads: Threads) -> UUID:
    return (await threads.open(project, "Count cars", None)).id


@pytest.fixture
def states(threads: Threads) -> States:
    async def states(thread_id: UUID) -> list[RunState]:
        return [one.state for one in await threads.runs(thread_id)]

    return states


@pytest.mark.parametrize("branch", ["work", None])
async def test_the_next_run_begins_once_the_copy_before_it_is_closed(
    branch: str | None,
    thread: UUID,
    threads: Threads,
    work: Work,
    close: Close,
    states: States,
    published: list[Task],
) -> None:
    first, second = [await threads.enter(thread, one, "engineer") for one in "ab"]
    family = await work(first)
    await family.finish(family.root)
    assert await states(thread) == [FINISHED, WAITING]
    await close(family.root, branch)
    assert await states(thread) == [FINISHED, OPENED]
    # It goes on from there.
    await work(second)
    source = published[-1].source
    assert source is not None
    assert source.branch == branch


async def test_the_next_run_begins_at_once_when_the_work_is_known(
    thread: UUID,
    threads: Threads,
    work: Work,
    store: Store,
    states: States,
) -> None:
    first, _ = [await threads.enter(thread, one, "engineer") for one in "ab"]
    family = await work(first)
    await store(family, family.root, "work")
    await family.finish(family.root)
    assert await states(thread) == [FINISHED, OPENED]


async def test_the_next_run_waits_for_a_copy_that_has_no_task_yet(
    thread: UUID,
    threads: Threads,
    work: Work,
    close: Close,
    store: Store,
    states: States,
) -> None:
    first, _ = [await threads.enter(thread, one, "engineer") for one in "ab"]
    family = await work(first)
    child = await _spawn(family, "a", family.root)
    await store(family, child, "part")
    await family.finish(child)
    await family.begin(family.root)
    # The copy below was not removed yet, so the one above kept its work.
    await family.finish(family.root)
    assert await states(thread) == [FINISHED, WAITING]
    await close(child)
    assert await states(thread) == [FINISHED, WAITING]
    await close(family.root, "work")
    assert await states(thread) == [FINISHED, OPENED]


async def test_a_thread_that_waits_for_a_copy_keeps_its_place(
    project: UUID,
    thread: UUID,
    threads: Threads,
    work: Work,
    close: Close,
    states: States,
) -> None:
    other = (await threads.open(project, "Count bicycles", None)).id
    first = await threads.enter(thread, "a", "engineer")
    await threads.enter(thread, "b")
    await threads.enter(other, "c")
    family = await work(first)
    await family.finish(family.root)
    assert await states(other) == [WAITING]
    await close(family.root)
    assert await states(thread) == [FINISHED, OPENED]
    assert await states(other) == [WAITING]


@pytest.mark.parametrize("end", ["finish", "fail"])
async def test_a_thread_whose_line_is_empty_or_held_makes_room_at_once(
    end: str,
    project: UUID,
    thread: UUID,
    threads: Threads,
    work: Work,
    states: States,
) -> None:
    other = (await threads.open(project, "Count bicycles", None)).id
    first = await threads.enter(thread, "a", "engineer")
    if end == "fail":
        await threads.enter(thread, "b")
    await threads.enter(other, "c")
    family = await work(first)
    await getattr(family, end)(family.root)
    assert await states(other) == [OPENED]
