"""The confirmed result of a thread moves the branch that threads start from."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from agent_xt_common.messaging.events import BranchStored, BranchStoredData
from agent_xt_common.messaging.turns import BringIn, BroughtIn, CloseCopy, CopyClosed
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.results import Results
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.turns.closing import Closing
from agent_xt_server.domain.turns.events import Events

ONE, TWO = "0a" * 20, "0b" * 20
Work = Callable[[UUID], Awaitable[Any]]


class Yard:
    """A project whose threads leave work, and the queue of its tasks."""

    def __init__(
        self,
        project_id: UUID,
        api: AsyncClient,
        threads: Threads,
        work: Work,
        events: Events,
        tasks: Tasks,
        closing: Closing,
        queues: tuple[list[CloseCopy], list[BringIn]],
    ) -> None:
        self.project_id = project_id
        self.api = api
        self._threads = threads
        self._work = work
        self._events = events
        self._tasks = tasks
        self._closing = closing
        self._to_close, self._to_bring_in = queues

    async def thread(self, title: str) -> UUID:
        return (await self._threads.open(self.project_id, title, None)).id

    async def run(
        self, thread: UUID, commit: str | None = None, *, closed: bool = True
    ) -> CloseCopy:
        """Let a run finish and leave a commit. Return the task to close its copy."""
        family = await self._work(await self._threads.enter(thread, "a", "engineer"))
        if commit is not None:
            data = BranchStoredData(
                branch=commit[:4], commit=commit, origin=None, thread=None
            )
            frame = family._frame(family.root)
            await self._events.take(BranchStored(**frame, data=data))
        await family.finish(family.root)
        await self._tasks.publish()
        task = self._to_close[-1]
        if closed:
            await self.close_copy(task)
        return task

    async def close_copy(self, task: CloseCopy) -> None:
        owner = task.workplace.owner
        await self._closing.closed(
            CopyClosed(task=task.id, owner=owner, branch=None, kept=None)
        )

    async def close(self, thread: UUID, take: bool | None = True) -> Any:
        """Close a thread and return its result."""
        body = None if take is None else {"take_result": take}
        answer = await self.api.post(f"/api/threads/{thread}/close", json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()["result"]

    async def result(self, thread: UUID) -> Any:
        return (await self.api.get(f"/api/threads/{thread}")).json()["result"]

    async def handed_out(self) -> list[BringIn]:
        """Return the tasks to bring a result in that are new since the last look."""
        before = len(self._to_bring_in)
        await self._tasks.publish()
        return self._to_bring_in[before:]


def _result(
    state: str, commit: str | None = None, branch: str | None = None
) -> dict[str, str | None]:
    return {"state": state, "commit": commit, "start_branch": branch}


@pytest.fixture
def yard_of(
    projects: Projects,
    api: AsyncClient,
    threads: Threads,
    work: Work,
    events: Events,
    tasks: Tasks,
    closing: Closing,
    to_close: list[CloseCopy],
    to_bring_in: list[BringIn],
) -> Callable[..., Awaitable[Yard]]:
    async def yard(**fields: Any) -> Yard:
        project = await projects.enter("parking", **fields)
        queues = (to_close, to_bring_in)
        return Yard(project.id, api, threads, work, events, tasks, closing, queues)

    return yard


YardOf = Callable[..., Awaitable[Yard]]


@pytest.fixture
async def yard(yard_of: YardOf) -> Yard:
    return await yard_of(makes_repository=True, notices=False)


def _brought(task: BringIn, state: str = "brought_in") -> BroughtIn:
    return BroughtIn.model_validate({"task": task.id, "state": state, "branch": "main"})


async def test_a_result_is_brought_in_when_its_thread_is_closed(
    yard: Yard, results: Results
) -> None:
    thread = await yard.thread("Count")
    assert await yard.result(thread) is None
    await yard.run(thread, ONE)
    await yard.run(thread, TWO)
    # A run that leaves nothing does not hide the work before it.
    await yard.run(thread)
    assert await yard.close(thread) == _result("waiting", TWO)
    (task,) = await yard.handed_out()
    assert (task.commit, task.start_branch, task.with_files) == (TWO, None, True)
    for _ in range(2):
        await results.brought_in(_brought(task))
    # An answer that comes late changes nothing.
    await results.brought_in(_brought(task, "beside"))
    assert await yard.result(thread) == _result("brought_in", TWO, "main")
    # Neither does closing it or asking for it once more.
    assert await yard.close(thread) == _result("brought_in", TWO, "main")
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.json()["result"] == _result("brought_in", TWO, "main")
    assert await yard.handed_out() == []


@pytest.mark.parametrize("take", [False, None])
async def test_a_thread_that_is_given_up_moves_nothing(
    take: bool | None, yard: Yard
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    assert await yard.close(thread, take) == _result("not_asked")
    assert await yard.handed_out() == []
    # A person can still ask for it.
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.json()["result"] == _result("waiting", ONE)
    assert len(await yard.handed_out()) == 1


async def test_the_results_of_a_project_come_one_after_the_other(
    yard: Yard, results: Results
) -> None:
    first, second = await yard.thread("One"), await yard.thread("Two")
    await yard.run(first, ONE)
    await yard.run(second, TWO)
    await yard.close(second)
    await yard.close(first)
    (task,) = await yard.handed_out()
    assert task.commit == TWO
    await results.brought_in(_brought(task))
    (task,) = await yard.handed_out()
    assert task.commit == ONE
    await results.brought_in(_brought(task, "beside"))
    assert await yard.result(first) == _result("beside", ONE, "main")


@pytest.mark.parametrize("state", ["beside", "in_use", "failed"])
async def test_a_result_that_stayed_out_can_be_asked_for_again(
    state: str, yard: Yard, results: Results
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    (task,) = await yard.handed_out()
    await results.brought_in(_brought(task, state))
    assert (await yard.result(thread))["state"] == state
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.json()["result"] == _result("waiting", ONE)
    (again,) = await yard.handed_out()
    assert again.id != task.id
    # The answer to the first task counts no more.
    await results.brought_in(_brought(task))
    assert (await yard.result(thread))["state"] == "waiting"


async def test_a_result_waits_for_a_copy_that_is_not_closed(yard: Yard) -> None:
    thread, empty = await yard.thread("One"), await yard.thread("Two")
    to_close = await yard.run(thread, ONE, closed=False)
    nothing = await yard.run(empty, closed=False)
    assert await yard.close(thread) == _result("waiting")
    assert await yard.close(empty) == _result("waiting")
    assert await yard.handed_out() == []
    await yard.close_copy(nothing)
    assert await yard.result(empty) == _result("nothing")
    await yard.close_copy(to_close)
    assert len(await yard.handed_out()) == 1


async def test_a_result_is_not_taken_while_a_run_works(
    yard: Yard, threads: Threads
) -> None:
    thread = await yard.thread("Count")
    await threads.enter(thread, "a", "engineer")
    url = f"/api/threads/{thread}"
    answer = await yard.api.post(f"{url}/close", json={"take_result": True})
    assert answer.status_code == 409
    assert (await yard.api.get(url)).json()["state"] == "open"
    # It can be given up.
    assert await yard.close(thread, take=False) == _result("not_asked")
    assert (await yard.api.post(f"{url}/bring-in")).status_code == 409


async def test_an_open_thread_has_no_result_to_bring_in(yard: Yard) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    path = f"/api/threads/{thread}/bring-in"
    assert (await yard.api.post(path)).status_code == 409


@pytest.mark.parametrize(
    ("fields", "moves"),
    [
        ({}, False),
        ({"repository": "parking"}, False),
        ({"moves_start": True}, False),
        ({"repository": "parking", "moves_start": True}, True),
        (
            {
                "repository": "parking",
                "moves_start": True,
                "remote": "https://git.example/parking",
            },
            False,
        ),
    ],
)
async def test_the_project_says_whether_its_start_moves(
    fields: dict[str, Any], moves: bool, yard_of: YardOf
) -> None:
    yard = await yard_of(notices=False, start_branch="team/next", **fields)
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    path = f"/api/threads/{thread}/bring-in"
    if not moves:
        assert await yard.close(thread) == _result("not_asked")
        assert (await yard.api.post(path)).status_code == 409
        return
    assert await yard.close(thread) == _result("waiting", ONE)
    (task,) = await yard.handed_out()
    assert (task.start_branch, task.with_files) == ("team/next", False)


async def test_a_made_repository_always_moves(yard: Yard) -> None:
    url = f"/api/projects/{yard.project_id}"
    assert (await yard.api.get(url)).json()["moves_start"]
    changed = await yard.api.patch(url, json={"moves_start": False})
    assert changed.json()["moves_start"]


async def test_the_console_and_an_unknown_task_have_no_result(
    yard: Yard, results: Results
) -> None:
    threads = (await yard.api.get(f"/api/projects/{yard.project_id}/threads")).json()
    path = f"/api/threads/{threads[0]['id']}/bring-in"
    assert (await yard.api.post(path)).status_code == 409
    unknown = BroughtIn(task=uuid4(), state="brought_in", branch="main")
    await results.brought_in(unknown)


async def test_an_archived_project_moves_nothing(
    yard: Yard, projects: Projects
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread, take=False)
    await projects.archive(yard.project_id)
    path = f"/api/threads/{thread}/bring-in"
    assert (await yard.api.post(path)).status_code == 409
