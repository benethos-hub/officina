"""A closed thread is opened again. What was taken of it before stays taken."""

from __future__ import annotations

import itertools
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest

from benethos_officina_common.messaging.console import (
    AddTask,
    AskConsole,
    Done,
    ListThreads,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import BringIn, BroughtIn
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.console.overview import in_words, standings
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.threads import Threads
from given_messages import usual

ONE, TWO = "0a" * 20, "0b" * 20
YardOf = Callable[..., Awaitable[Any]]


@pytest.fixture
async def yard(yard_of: YardOf) -> Any:
    """A project in which a worker moves the branch that threads start from."""
    return await yard_of(makes_repository=True, notices=False)


async def _again(yard: Any, thread: UUID) -> Any:
    """Open a thread again and return it."""
    answer = await yard.api.post(f"/api/threads/{thread}/reopen")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _refused(yard: Any, thread: UUID) -> tuple[int, str]:
    answer = await yard.api.post(f"/api/threads/{thread}/reopen")
    return answer.status_code, answer.json()["detail"]


async def _brought(yard: Any, results: Results, state: str = "brought_in") -> BringIn:
    """Let a worker answer to the only new task to bring a result in."""
    (task,) = await yard.handed_out()
    fields = {"task": task.id, "state": state, "branch": "main"}
    await results.brought_in(BroughtIn.model_validate(usual(BroughtIn) | fields))
    assert isinstance(task, BringIn)
    return task


async def _count_runs(yard: Any, thread: UUID) -> int:
    return len((await yard.api.get(f"/api/threads/{thread}/runs")).json())


def _short(result: Any) -> tuple[Any, ...]:
    return tuple(result[name] for name in ("state", "taken", "commit", "counts_to"))


async def test_what_was_taken_stays_and_new_work_is_taken_anew(
    yard: Any, results: Results
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    await _brought(yard, results)
    opened = await _again(yard, thread)
    assert (opened["state"], opened["closed_by_user"]) == ("open", None)
    assert opened["result"] is None
    assert _short(opened["taken_before"]) == ("brought_in", True, ONE, 1)
    assert opened["taken_before"]["confirmed_by_user"] == yard.user
    # No run begins, and no worker gets a task.
    assert (await _count_runs(yard, thread), await yard.handed_out()) == (1, [])
    assert await _again(yard, thread) == opened

    await yard.run(thread, TWO)
    # Nobody has taken what came since.
    assert await yard.handed_out() == []
    assert _short(await yard.close(thread)) == ("waiting", True, TWO, None)
    assert (await _brought(yard, results)).commit == TWO
    told = (await yard.api.get(f"/api/threads/{thread}")).json()
    assert _short(told["result"]) == ("brought_in", True, TWO, None)
    assert told["taken_before"] == opened["taken_before"]
    # The newest one holds the work of those before it.
    opened = await _again(yard, thread)
    assert _short(opened["taken_before"]) == ("brought_in", True, TWO, 2)


@pytest.mark.parametrize("became", ["in_use", "failed", "beside", "left", None])
async def test_work_that_did_not_arrive_goes_along_with_the_next_result(
    became: str | None, yard: Any, results: Results
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread, take=became is not None)
    if became is not None:
        await _brought(yard, results, "failed" if became == "left" else became)
    if became == "left":
        await yard.api.post(f"/api/threads/{thread}/leave-result")
    opened = await _again(yard, thread)
    assert (opened["result"], opened["taken_before"]) == (None, None)
    # Nobody has to decide on it any more.
    waits = await yard.api.get(f"/api/waiting/results?project={yard.project_id}")
    assert waits.json() == []
    await yard.run(thread)
    assert _short(await yard.close(thread)) == ("waiting", True, ONE, None)
    assert (await _brought(yard, results)).commit == ONE


async def test_a_result_on_its_way_holds_its_thread_closed(
    yard: Any, results: Results
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    reason = (
        "The result of the thread is on its way. Once that is settled, the thread can"
        " be opened again."
    )
    assert await _refused(yard, thread) == (409, reason)
    assert await yard.state(thread) == "closed"
    await _brought(yard, results)
    assert (await _again(yard, thread))["state"] == "open"


@pytest.mark.parametrize("take", [True, False, None])
async def test_without_a_run_since_what_was_taken_counts_again(
    take: bool | None, yard: Any, results: Results
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    await _brought(yard, results)
    before = await yard.result(thread)
    for _ in range(2):
        await _again(yard, thread)
        assert await yard.close(thread, take) == before
    told = (await yard.api.get(f"/api/threads/{thread}")).json()
    assert (told["state"], told["taken_before"]) == ("closed", None)
    assert await yard.handed_out() == []


async def test_a_result_that_a_project_had_no_use_for_can_be_taken_once_it_has(
    yard_of: YardOf, results: Results
) -> None:
    yard = await yard_of(repository="parking", notices=False)
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    assert _short(await yard.close(thread)) == ("not_asked", True, None, None)
    opened = await _again(yard, thread)
    assert _short(opened["taken_before"]) == ("not_asked", True, None, 1)
    url = f"/api/projects/{yard.project_id}"
    await yard.api.patch(url, json={"moves_start": True})
    assert _short(await yard.close(thread)) == ("waiting", True, ONE, None)
    assert (await _brought(yard, results)).commit == ONE


async def _outside(yard: Any) -> list[str]:
    """Return the titles of the threads whose work new threads lack."""
    path = f"/api/projects/{yard.project_id}/threads/page"
    page = (await yard.api.get(path, params={"state": "outside"})).json()
    return [one["title"] for one in page["threads"]]


async def _told(yard: Any, database: Database) -> str:
    """Return what the coordinator reads of the only thread of a project."""
    async with database.transaction() as data:
        project = await data.projects.one(yard.project_id)
        assert project is not None
        (standing,) = await standings(data, project)
        return in_words(standing)


@pytest.mark.parametrize("commit", [None, TWO])
async def test_work_since_then_can_be_given_up_alone(
    commit: str | None, yard: Any, results: Results, database: Database
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    await _brought(yard, results)
    await _again(yard, thread)
    await yard.run(thread, commit)
    assert _short(await yard.close(thread, take=False)) == (
        "not_asked",
        False,
        None,
        None,
    )
    told = (await yard.api.get(f"/api/threads/{thread}")).json()
    assert _short(told["taken_before"]) == ("brought_in", True, ONE, 1)
    # New threads start with the first run, and lack nothing when that was all.
    assert await _outside(yard) == ([] if commit is None else ["Count"])
    assert await _told(yard, database) == (
        "Opened by a person. Closed. Its result was taken after run 1. New threads"
        " start with its result. What came after that run was not taken."
    )


async def test_a_thread_of_a_project_without_a_repository_goes_on(
    yard_of: YardOf,
) -> None:
    yard = await yard_of(notices=False)
    thread = await yard.thread("Count")
    await yard.run(thread)
    await yard.close(thread)
    opened = await _again(yard, thread)
    assert _short(opened["taken_before"]) == ("not_asked", True, None, 1)
    await yard.run(thread)
    assert _short(await yard.close(thread)) == ("not_asked", True, None, None)


async def test_a_thread_without_a_run_had_nothing_to_take(yard: Any) -> None:
    thread = await yard.thread("Count")
    assert _short(await yard.close(thread)) == ("nothing", True, None, None)
    opened = await _again(yard, thread)
    assert (opened["result"], opened["taken_before"]) == (None, None)


async def test_a_line_that_is_held_stays_so(yard: Any) -> None:
    thread = await yard.thread("Count")
    path = f"/api/threads/{thread}/runs"
    run = (await yard.api.post(path, json={"task": "Count."})).json()["id"]
    assert (await yard.api.post(f"/api/runs/{run}/stop")).status_code == 200
    await yard.close(thread, take=False)
    assert (await _again(yard, thread))["held_by"] == run


async def test_a_thread_that_stays_as_it_is(yard: Any, projects: Projects) -> None:
    path = f"/api/projects/{yard.project_id}/threads"
    (console,) = (await yard.api.get(path)).json()
    assert await _again(yard, console["id"]) == console
    assert (await _refused(yard, uuid4()))[0] == 404
    thread = await yard.thread("Count")
    await yard.close(thread)
    await projects.archive(yard.project_id)
    reason = "The project is archived. It takes no task."
    assert await _refused(yard, thread) == (409, reason)


async def test_a_closed_thread_says_how_it_takes_a_task(yard: Any) -> None:
    thread = await yard.thread("Count")
    await yard.close(thread)
    path = f"/api/threads/{thread}/runs"
    refused = await yard.api.post(path, json={"task": "Go on."})
    reason = "The thread is closed. It takes a task once somebody opens it again."
    assert (refused.status_code, refused.json()["detail"]) == (409, reason)
    await _again(yard, thread)
    assert (await yard.api.post(path, json={"task": "Go on."})).status_code == 201


async def test_the_coordinator_and_the_agents_learn_what_was_taken(
    yard: Any, results: Results, database: Database
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    await _brought(yard, results)
    await _again(yard, thread)
    said = (
        "Its result was taken after run 1. New threads start with its result. The"
        " thread was opened again since. What a run after that one leaves is confirmed"
        " anew."
    )
    told = await _told(yard, database)
    assert told == f"Opened by a person. {said} It is at rest."
    path = f"/api/threads/{thread}/runs"
    await yard.api.post(path, json={"task": "Go on."})
    family = await yard.begin_last(thread)
    assert said in (await family.briefing()).record


@pytest.fixture
async def coordinator(
    yard: Any,
    threads: Threads,
    work: Callable[[UUID], Awaitable[Any]],
    console_requests: Console,
) -> Callable[[Any], Awaitable[str]]:
    """The coordinator of the project. It asks for something and returns the answer."""
    (console,) = await threads.of_project(yard.project_id)
    family = await work(await threads.enter(console.id, "How many cars are there?"))
    step = itertools.count(4, 2)

    async def asks(request: Any) -> str:
        call = AskConsole(
            agent_id=family.root,
            turn=family.turn_of(family.root),
            step=next(step),
            call_id="a",
            request=request,
        )
        answer = await console_requests.ask(call)
        assert isinstance(answer, Done | NotAllowed), answer
        return answer.text if isinstance(answer, Done) else answer.reason

    return asks


async def test_a_task_of_the_coordinator_opens_a_closed_thread_again(
    yard: Any, results: Results, coordinator: Callable[[Any], Awaitable[str]]
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    task = AddTask(thread="count", task="Count the red ones too.")
    refused = await coordinator(task)
    assert refused.startswith("The result of the thread is on its way.")
    assert await _count_runs(yard, thread) == 1
    await _brought(yard, results)
    assert await coordinator(task) == (
        "The thread is open again. The task is entered. It has begun. What was"
        " confirmed of it before stays so. What comes now is confirmed anew."
    )
    told = (await yard.api.get(f"/api/threads/{thread}")).json()
    assert (told["state"], told["result"]) == ("open", None)
    assert _short(told["taken_before"]) == ("brought_in", True, ONE, 1)
    assert await yard.handed_out() == []
    assert "Its result was taken after run 1." in await coordinator(ListThreads())


async def test_the_table_holds_one_result_of_now(
    yard: Any, results: Results, tables: str
) -> None:
    thread = await yard.thread("Count")
    for commit in (ONE, TWO):
        await yard.run(thread, commit)
        await yard.close(thread)
        await _brought(yard, results)
        await _again(yard, thread)
    await yard.close(thread)
    with psycopg.connect(tables) as connection:
        rows = connection.execute(
            "SELECT commit, counts_to_place FROM thread_results ORDER BY position"
        ).fetchall()
    assert rows == [(ONE, 1), (TWO, None)]
