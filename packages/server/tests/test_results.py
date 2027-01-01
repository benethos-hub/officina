"""The confirmed result of a thread moves the branch that threads start from."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest

from benethos_officina_common.messaging.turns import BringIn, BroughtIn
from benethos_officina_common.states import ResultState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.results import on_their_way
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.records import NewThread
from benethos_officina_server.shared.results import ON_THEIR_WAY
from given_messages import given, usual

ONE, TWO = "0a" * 20, "0b" * 20
Work = Callable[[UUID], Awaitable[Any]]


def _result(
    yard: Any, state: str, commit: str | None = None, branch: str | None = None
) -> dict[str, Any]:
    return {
        "state": state,
        "taken": True,
        "commit": commit,
        "start_branch": branch,
        "reason": None,
        "said": None,
        "confirmed_by_user": yard.user,
        "request_to_merge": None,
        "counts_to": None,
    }


# Nobody confirmed it, so it names no user.
NOT_TAKEN = {
    "state": "not_asked",
    "taken": False,
    "request_to_merge": None,
    "commit": None,
    "start_branch": None,
    "reason": None,
    "said": None,
    "confirmed_by_user": None,
    "counts_to": None,
}
YardOf = Callable[..., Awaitable[Any]]


@pytest.fixture
async def yard(yard_of: YardOf) -> Any:
    return await yard_of(makes_repository=True, notices=False)


def _brought(task: BringIn, state: str = "brought_in") -> BroughtIn:
    return BroughtIn.model_validate(
        usual(BroughtIn) | {"task": task.id, "state": state, "branch": "main"}
    )


async def test_a_result_is_brought_in_when_its_thread_is_closed(
    yard: Any, results: Results
) -> None:
    thread = await yard.thread("Count")
    assert await yard.result(thread) is None
    await yard.run(thread, ONE)
    await yard.run(thread, TWO)
    # A run that leaves nothing does not hide the work before it.
    await yard.run(thread)
    assert await yard.close(thread) == _result(yard, "waiting", TWO)
    (task,) = await yard.handed_out()
    assert (task.commit, task.start_branch, task.with_files) == (TWO, None, True)
    for _ in range(2):
        await results.brought_in(_brought(task))
    # An answer that comes late changes nothing.
    await results.brought_in(_brought(task, "beside"))
    assert await yard.result(thread) == _result(yard, "brought_in", TWO, "main")
    # Neither does closing it or asking for it once more.
    assert await yard.close(thread) == _result(yard, "brought_in", TWO, "main")
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.json()["result"] == _result(yard, "brought_in", TWO, "main")
    assert await yard.handed_out() == []


@pytest.mark.parametrize("take", [False, None])
async def test_a_thread_that_is_given_up_moves_nothing(
    take: bool | None, yard: Any
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    assert await yard.close(thread, take) == NOT_TAKEN
    assert await yard.handed_out() == []
    # A person can still ask for it.
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.json()["result"] == _result(yard, "waiting", ONE)
    assert len(await yard.handed_out()) == 1


async def test_the_results_of_a_project_come_one_after_the_other(
    yard: Any, results: Results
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
    # The folder of the types names nobody who brings both together.
    stayed = _result(yard, "beside", ONE, "main") | {"reason": "no_agent"}
    assert await yard.result(first) == stayed
    assert await yard.state(first) == "closed"


async def test_what_is_on_its_way_is_found_among_all_threads(
    yard: Any, projects: Projects, database: Database, user_id: UUID
) -> None:
    other = await projects.enter("garden")
    async with database.transaction() as data:
        # One thread without a result, and two for each state that a result can have.
        for number, state in enumerate([None, *ResultState, *reversed(ResultState)]):
            for project in (yard.project_id, other.id):
                thread = NewThread(
                    id=uuid4(),
                    project_id=project,
                    title="Count",
                    short=f"c{number}",
                    opened_by_id=user_id,
                )
                await data.threads.add(thread)
                # An earlier result is none that is on its way.
                await data.results.ask(thread.id, ResultState.WAITING)
                await data.results.keep(thread.id, counts_to=1)
                if state is not None:
                    await data.results.ask(thread.id, state)
        asked = [
            (one.result.state != ResultState.JOINING, one.result.asked_at, one)
            for one in await data.threads.of_project(yard.project_id)
            if one.result is not None and one.result.state in ON_THEIR_WAY
        ]
        found = await on_their_way(data, yard.project_id)
    assert len(found) == 2 * len(ON_THEIR_WAY)
    # One that agents bring together comes first, and then the one that waits longest.
    assert found == [one for *_, one in sorted(asked, key=lambda one: one[:2])]


async def test_a_lost_task_holds_the_other_results_up_for_ten_minutes(
    yard: Any, results: Results, tasks: Tasks, tables: str
) -> None:
    async def handed_out_after(minutes: int) -> list[BringIn]:
        with psycopg.connect(tables) as connection:
            connection.execute(
                "UPDATE tasks SET published_at = now() - make_interval(mins => %s)",
                [minutes],
            )
        await tasks.find_lost()
        found: list[BringIn] = await yard.handed_out()
        return found

    first, second = await yard.thread("One"), await yard.thread("Two")
    await yard.run(first, ONE)
    await yard.run(second, TWO)
    await yard.close(first)
    await yard.close(second)
    (lost,) = await yard.handed_out()
    assert await handed_out_after(9) == []
    assert await handed_out_after(11) == [lost]
    # Both workers answer. The first answer counts, and the next result goes out once.
    await results.brought_in(_brought(lost))
    await results.brought_in(_brought(lost, "failed"))
    assert (await yard.result(first))["state"] == "brought_in"
    (task,) = await yard.handed_out()
    assert task.commit == TWO
    await results.brought_in(_brought(task))
    assert await handed_out_after(11) == []


async def test_a_task_that_has_nothing_to_bring_in_ends(
    yard: Any, tasks: Tasks, tables: str, caplog: pytest.LogCaptureFixture
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    # Nothing known leads to this. The task would come round for good.
    with psycopg.connect(tables) as connection:
        for table in ("agents", "runs"):
            connection.execute(f"UPDATE {table} SET branch = NULL, commit = NULL")
    assert await yard.handed_out() == []
    with psycopg.connect(tables) as connection:
        found = connection.execute(
            "SELECT id, ended FROM tasks WHERE kind = 'bring_in'"
        ).fetchall()
    ((task_id, ended),) = found
    assert ended
    assert f"The task {task_id} has nothing to bring in." in caplog.text


@pytest.mark.parametrize("state", ["beside", "in_use", "failed"])
async def test_a_result_that_stayed_out_can_be_asked_for_again(
    state: str, yard: Any, results: Results
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    (task,) = await yard.handed_out()
    await results.brought_in(_brought(task, state))
    assert (await yard.result(thread))["state"] == state
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.json()["result"] == _result(yard, "waiting", ONE)
    (again,) = await yard.handed_out()
    assert again.id != task.id
    # The answer to the first task counts no more.
    await results.brought_in(_brought(task))
    assert (await yard.result(thread))["state"] == "waiting"


async def test_a_result_waits_for_a_copy_that_is_not_closed(yard: Any) -> None:
    thread, empty = await yard.thread("One"), await yard.thread("Two")
    to_close = await yard.run(thread, ONE, closed=False)
    nothing = await yard.run(empty, closed=False)
    assert await yard.close(thread) == _result(yard, "waiting")
    assert await yard.close(empty) == _result(yard, "waiting")
    assert await yard.handed_out() == []
    await yard.close_copy(nothing)
    assert await yard.result(empty) == _result(yard, "nothing")
    await yard.close_copy(to_close)
    assert len(await yard.handed_out()) == 1


async def test_a_result_is_not_taken_while_a_run_works(
    yard: Any, threads: Threads
) -> None:
    thread = await yard.thread("Count")
    await threads.enter(thread, "a", "engineer")
    url = f"/api/threads/{thread}"
    answer = await yard.api.post(f"{url}/close", json={"take_result": True})
    reason = "A run of the thread works or waits, so its result is not final."
    assert (answer.status_code, answer.json()["detail"]) == (409, reason)
    assert (await yard.api.get(url)).json()["state"] == "open"
    # It can be given up.
    assert await yard.close(thread, take=False) == NOT_TAKEN
    assert (await yard.api.post(f"{url}/bring-in")).status_code == 409


async def test_an_open_thread_has_no_result_to_bring_in(yard: Any) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    reason = "The thread is open. Close it to bring its result in."
    assert (answer.status_code, answer.json()["detail"]) == (409, reason)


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
        assert await yard.close(thread) == _result(yard, "not_asked")
        assert (await yard.api.post(path)).status_code == 409
        return
    assert await yard.close(thread) == _result(yard, "waiting", ONE)
    (task,) = await yard.handed_out()
    assert (task.start_branch, task.with_files) == ("team/next", False)


async def test_a_result_at_a_worker_stays_as_it_is_until_the_report(
    yard_of: YardOf, results: Results
) -> None:
    yard = await yard_of(notices=False, repository="parking", moves_start=True)
    first, second = await yard.thread("One"), await yard.thread("Two")
    await yard.run(first, ONE)
    await yard.close(first)
    (task,) = await yard.handed_out()
    to_close = await yard.run(second, TWO, closed=False)
    await yard.close(second)
    url = f"/api/projects/{yard.project_id}"
    changed = await yard.api.patch(url, json={"moves_start": False})
    assert changed.status_code == 200
    # The close of the copy hands out what waits.
    await yard.close_copy(to_close)
    assert (await yard.result(second))["state"] == "not_asked"
    assert (await yard.result(first))["state"] == "waiting"
    await results.brought_in(_brought(task))
    assert await yard.result(first) == _result(yard, "brought_in", ONE, "main")


async def test_a_made_repository_always_moves(yard: Any) -> None:
    url = f"/api/projects/{yard.project_id}"
    assert (await yard.api.get(url)).json()["moves_start"]
    changed = await yard.api.patch(url, json={"moves_start": False})
    assert changed.json()["moves_start"]


async def test_the_console_and_an_unknown_task_have_no_result(
    yard: Any, results: Results
) -> None:
    threads = (await yard.api.get(f"/api/projects/{yard.project_id}/threads")).json()
    path = f"/api/threads/{threads[0]['id']}/bring-in"
    assert (await yard.api.post(path)).status_code == 409
    unknown = given(BroughtIn, task=uuid4(), state="brought_in", branch="main")
    await results.brought_in(unknown)


async def _outside(yard: Any) -> tuple[list[str], int, int]:
    """Return the titles in the filter, its number and the one at the project."""
    path = f"/api/projects/{yard.project_id}/threads/page"
    page = (await yard.api.get(path, params={"state": "outside"})).json()
    (project,) = (await yard.api.get("/api/overview/projects")).json()["projects"]
    titles = sorted(one["title"] for one in page["threads"])
    return titles, page["by_state"]["outside"], project["threads_outside"]


async def test_work_that_new_threads_lack_can_be_found(
    yard: Any, results: Results
) -> None:
    async def closed(title: str, commit: str | None, *, take: bool) -> None:
        thread = await yard.thread(title)
        await yard.run(thread, commit)
        await yard.close(thread, take)

    assert await _outside(yard) == ([], 0, 0)
    await closed("given up", ONE, take=False)
    await closed("nothing left", None, take=False)
    # An open thread is at work on its result.
    await yard.run(await yard.thread("open"), ONE)
    for state in ("brought_in", "in_use", "beside"):
        await closed(state, ONE, take=True)
        (task,) = await yard.handed_out()
        await results.brought_in(_brought(task, state))
    await closed("on its way", ONE, take=True)
    titles = ["beside", "given up", "in_use"]
    assert await _outside(yard) == (titles, 3, 3)


async def test_a_project_that_moves_nothing_misses_no_work(yard_of: YardOf) -> None:
    yard = await yard_of(repository="parking", notices=False)
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    assert await _outside(yard) == ([], 0, 0)
    url = f"/api/projects/{yard.project_id}"
    await yard.api.patch(url, json={"moves_start": True})
    assert await _outside(yard) == (["Count"], 1, 1)


async def test_an_archived_project_moves_nothing(yard: Any, projects: Projects) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread, take=False)
    await projects.archive(yard.project_id)
    path = f"/api/threads/{thread}/bring-in"
    assert (await yard.api.post(path)).status_code == 409
