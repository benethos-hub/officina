"""The runs of a thread work one after another."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.turns import AnyTask, Task
from benethos_officina_common.states import AgentState, RunState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages

OPENED, WAITING, RUNNING = RunState.OPENED, RunState.WAITING, RunState.RUNNING
FINISHED, FAILED, STOPPED = RunState.FINISHED, RunState.FAILED, RunState.STOPPED

BeginRun = Callable[..., Awaitable[UUID]]
Work = Callable[[UUID], Awaitable[Any]]


@pytest.fixture
async def project(projects: Projects) -> UUID:
    return (await projects.enter("parking")).id


@pytest.fixture
async def thread(project: UUID, threads: Threads) -> UUID:
    return (await threads.open(project, "Count cars", None)).id


@pytest.fixture
def states(threads: Threads) -> Callable[[UUID], Awaitable[list[RunState]]]:
    async def states(thread_id: UUID) -> list[RunState]:
        return [one.state for one in await threads.runs(thread_id)]

    return states


States = Callable[[UUID], Awaitable[list[RunState]]]


async def test_three_runs_work_one_after_another(
    thread: UUID, threads: Threads, work: Work, states: States, published: list[Task]
) -> None:
    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    assert await states(thread) == [OPENED, WAITING, WAITING]
    family = await work(first)
    assert [one.run_id for one in published] == [first]
    await family.finish(family.root)
    assert await states(thread) == [FINISHED, OPENED, WAITING]
    family = await work(second)
    assert await states(thread) == [FINISHED, RUNNING, WAITING]
    await family.finish(family.root)
    family = await work(third)
    await family.finish(family.root)
    assert await states(thread) == [FINISHED] * 3
    assert [one.run_id for one in published] == [first, second, third]
    assert [one.place for one in await threads.runs(thread)] == [1, 2, 3]
    # Nothing holds the line. The next run begins at once.
    await threads.enter(thread, "d")
    assert await states(thread) == [FINISHED] * 3 + [OPENED]


async def test_the_last_place_of_a_line_is_that_of_its_newest_run(
    project: UUID, thread: UUID, threads: Threads, database: Database
) -> None:
    other = await threads.open(project, "Paint the gate", None)
    for task in "ab":
        await threads.enter(other.id, task)
    async with database.transaction() as data:
        assert await data.runs.last_place(other.id) == 2
        assert await data.runs.last_place(thread) == 0


async def test_the_line_goes_on_over_a_restart(
    thread: UUID, threads: Threads, work: Work, tables: str
) -> None:
    first, second = [await threads.enter(thread, one) for one in "ab"]
    family = await work(first)
    await family.finish(family.root)
    # The server goes away before it handed out the task of the second run.
    handed_out: list[AnyTask] = []

    class Queue:
        async def publish(self, task: AnyTask) -> None:
            handed_out.append(task)

    database = Database(tables)
    await Tasks(database, Queue()).publish()
    await database.close()
    assert [one.run_id for one in handed_out] == [second]


@pytest.mark.parametrize("end", [FAILED, STOPPED])
async def test_a_run_without_success_holds_the_line(
    end: RunState,
    thread: UUID,
    threads: Threads,
    runs: Runs,
    work: Work,
    states: States,
) -> None:
    first, second = [await threads.enter(thread, one) for one in "ab"]
    family = await work(first)
    assert not (await threads.go_on(thread)).held
    assert await states(thread) == [RUNNING, WAITING]
    if end == FAILED:
        await family.fail(family.root)
    else:
        await runs.stop(first)
    # What is entered now waits too, also when nothing else does.
    await runs.take_out(second)
    # The one that was taken out holds nobody up.
    assert (await threads.one(thread)).held_by == first
    third = await threads.enter(thread, "c")
    await threads.enter(thread, "d")
    assert await states(thread) == [end, STOPPED, WAITING, WAITING]

    assert not (await threads.go_on(thread)).held
    assert await states(thread) == [end, STOPPED, OPENED, WAITING]
    # Twice does no harm.
    await threads.go_on(thread)
    assert await states(thread) == [end, STOPPED, OPENED, WAITING]
    family = await work(third)
    await family.finish(family.root)
    assert await states(thread) == [end, STOPPED, FINISHED, OPENED]


async def test_a_run_whose_workers_were_lost_holds_the_line(
    thread: UUID, threads: Threads, work: Work, states: States
) -> None:
    first, _ = [await threads.enter(thread, one) for one in "ab"]
    family = await work(first)
    for _ in range(3):
        await family.begin(family.root)
    assert await states(thread) == [FAILED, WAITING]


async def test_a_line_that_is_let_go_on_with_nobody_in_it_is_free(
    thread: UUID, threads: Threads, runs: Runs, states: States
) -> None:
    await runs.stop(await threads.enter(thread, "a"))
    await threads.go_on(thread)
    await threads.enter(thread, "b")
    assert await states(thread) == [STOPPED, OPENED]


async def test_a_held_line_goes_on_with_a_run_that_is_entered(
    thread: UUID, threads: Threads, runs: Runs, states: States, live: Live
) -> None:
    async def enter(task: str) -> UUID:
        return await threads.enter(thread, task, go_on=True)

    await runs.stop(await enter("a"))
    assert (await threads.one(thread)).held
    # Nothing waits, so the new one begins.
    second = await enter("b")
    assert not (await threads.one(thread)).held
    assert await states(thread) == [STOPPED, OPENED]
    # What waits already comes first.
    await threads.enter(thread, "c")
    await runs.stop(second)
    with live.changes() as changes:
        await enter("d")
        told = [(await changes.next()).what for _ in range(3)]
    assert told == ["run", "run", "thread"]
    assert await states(thread) == [STOPPED, STOPPED, OPENED, WAITING]
    # A line that nothing holds stays as it is.
    await enter("e")
    assert await states(thread) == [STOPPED, STOPPED, OPENED, WAITING, WAITING]


async def test_a_run_that_is_refused_leaves_the_line_held(
    api: AsyncClient, thread: UUID, threads: Threads, runs: Runs
) -> None:
    await runs.stop(await threads.enter(thread, "a"))
    url = f"/api/threads/{thread}/runs"
    body = {"task": "b", "let_line_go_on": True}
    assert (await api.post(url, json=body | {"type": "writer"})).status_code == 422
    assert (await threads.one(thread)).held
    entered = await api.post(url, json=body)
    assert (entered.status_code, entered.json()["state"]) == (201, "opened")


async def test_the_runs_of_a_thread_come_with_their_answers(
    api: AsyncClient, thread: UUID, threads: Threads, work: Work, messages: Messages
) -> None:
    first, second = [await threads.enter(thread, one) for one in "ab"]
    family = await work(first)
    # The answer of a child is not the one of the run.
    await family.spawn("call-1")
    (child,) = await family.children()
    await family.wait("call-1")
    await family.begin(child)
    await messages.write(child, "Use euros.")
    await messages.write(child, "And cents.")
    await family.finish(child, "Counted.")
    await family.begin(family.root)
    await family.finish(family.root, "There are nine cars.")
    family = await work(second)
    await family.spawn("call-1")
    (child,) = await family.children()
    # The failure of a child is not the one of the run either.
    await family.begin(child)
    await family.fail(child)
    (_, running) = (await api.get(f"/api/threads/{thread}/runs")).json()
    assert (running["state"], running["failure"]) == ("running", None)
    await family.fail(family.root)
    read = (await api.get(f"/api/threads/{thread}/runs")).json()
    assert [(one["answer"], one["messages_not_taken"]) for one in read] == [
        ("There are nine cars.", ["Use euros.", "And cents."]),
        (None, []),
    ]
    assert [one["failure"] for one in read] == [
        None,
        {"error": "Error", "message": "broken"},
    ]


async def test_a_run_that_is_taken_out_is_passed_over(
    thread: UUID,
    threads: Threads,
    api: AsyncClient,
    work: Work,
    states: States,
    stored_runs: StoredRuns,
) -> None:
    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    url = f"/api/runs/{second}/take-out"
    other = {"Origin": "https://other.example"}
    assert (await api.post(url, headers=other)).status_code == 403
    taken_out = await api.post(url)
    assert (taken_out.status_code, taken_out.json()["state"]) == (200, "stopped")
    (agent,) = await stored_runs.agents(second)
    assert agent.state == AgentState.STOPPED
    # Neither one that is out already nor one that works can be taken out.
    assert (await api.post(url)).status_code == 409
    assert (await api.post(f"/api/runs/{first}/take-out")).status_code == 409
    assert (await api.post(f"/api/runs/{uuid4()}/take-out")).status_code == 404

    family = await work(first)
    await family.finish(family.root)
    assert await states(thread) == [FINISHED, STOPPED, OPENED]
    assert not (await threads.one(thread)).held
    await work(third)


async def test_two_threads_of_a_project_work_side_by_side(
    project: UUID, thread: UUID, threads: Threads, work: Work, states: States
) -> None:
    other = (await threads.open(project, "Count bicycles", None)).id
    first = await threads.enter(thread, "a")
    await threads.enter(thread, "b")
    await threads.enter(other, "c")
    assert await states(thread) == [OPENED, WAITING]
    assert await states(other) == [OPENED]
    family = await work(first)
    await family.fail(family.root)
    assert (await threads.one(thread)).held
    assert not (await threads.one(other)).held


async def test_a_project_says_how_many_threads_work_side_by_side(
    project: UUID,
    threads: Threads,
    projects: Projects,
    runs: Runs,
    work: Work,
    states: States,
) -> None:
    await projects.change(project, threads_at_work=2)
    one, two, three, four = [
        (await threads.open(project, title, None)).id for title in "abcd"
    ]
    first, _, second, *_ = [
        await threads.enter(place, "a task") for place in (one, one, two, three, four)
    ]
    assert await states(three) == await states(four) == [WAITING]
    # A thread that works goes on with its own line before another one begins.
    family = await work(first)
    await family.finish(family.root)
    assert await states(one) == [FINISHED, OPENED]
    assert await states(three) == [WAITING]
    # One that is held makes room.
    family = await work(second)
    await family.fail(family.root)
    assert await states(three) == [OPENED]
    assert await states(four) == [WAITING]
    # The line goes on, but it waits for its place.
    await threads.enter(two, "again", go_on=True)
    assert (await states(two))[-1] == WAITING
    await projects.change(project, threads_at_work=3)
    assert await states(four) == [OPENED]
    assert (await states(two))[-1] == WAITING
    await projects.change(project, threads_at_work=1)
    assert await states(four) == [OPENED]


async def test_the_console_works_beside_the_threads(
    project: UUID, thread: UUID, threads: Threads, projects: Projects, states: States
) -> None:
    await projects.change(project, threads_at_work=1)
    *_, console = await threads.of_project(project)
    await threads.enter(console.id, "a")
    await threads.enter(thread, "b")
    assert await states(console.id) == await states(thread) == [OPENED]


async def test_what_happens_at_once_leaves_one_run_at_work(
    thread: UUID, threads: Threads, runs: Runs, work: Work, states: States
) -> None:
    begun = await threads.enter(thread, "a")
    waits = await threads.enter(thread, "b")
    for _ in range(5):
        family = await work(begun)
        async with asyncio.timeout(10):
            entered, *_ = await asyncio.gather(
                threads.enter(thread, "c"),
                family.finish(family.root),
                runs.stop(waits),
                threads.go_on(thread),
            )
        # The run that waited was stopped before or after it began.
        await threads.go_on(thread)
        assert (await states(thread))[-1] == OPENED
        assert (await states(thread)).count(OPENED) == 1
        begun, waits = entered, await threads.enter(thread, "d")


async def test_a_thread_is_opened_and_read(api: AsyncClient, project: UUID) -> None:
    url = f"/api/projects/{project}/threads"
    (console,) = (await api.get(url)).json()
    answer = await api.post(url, json={"title": "Café: Cars & more!"})
    assert answer.status_code == 201
    thread = answer.json()
    assert (thread["title"], thread["short"]) == (
        "Café: Cars & more!",
        "cafe-cars-more",
    )
    assert (thread["state"], thread["held_by"]) == ("open", None)
    assert thread["branch"] is None
    assert thread["project_id"] == str(project)
    assert (await api.get(f"/api/threads/{thread['id']}")).json() == thread
    second = (await api.post(url, json={"title": "b", "short": "cars"})).json()
    assert second["short"] == "cars"
    assert (await api.get(url)).json() == [second, thread, console]


async def test_a_short_form_is_given_once_in_a_project(
    api: AsyncClient, project: UUID, projects: Projects
) -> None:
    url = f"/api/projects/{project}/threads"
    titles = ["Cars", "cars!", "CARS", "???", "a" * 60]
    opened = [(await api.post(url, json={"title": one})).json() for one in titles]
    shorts = [one["short"] for one in opened]
    assert shorts == ["cars", "cars-2", "cars-3", "thread", "a" * 40]
    taken = await api.post(url, json={"title": "Another", "short": "cars-2"})
    assert taken.status_code == 409
    other = (await projects.enter("other")).id
    url = f"/api/projects/{other}/threads"
    answer = await api.post(url, json={"title": "Another", "short": "cars-2"})
    assert answer.status_code == 201


async def test_threads_that_are_opened_at_once_get_different_short_forms(
    project: UUID, threads: Threads
) -> None:
    opened = await asyncio.gather(
        *(threads.open(project, "Cars", None) for _ in range(5))
    )
    assert len({one.short for one in opened}) == 5


@pytest.mark.parametrize(
    "body",
    [{}, {"title": ""}, {"title": " "}, {"title": "a" * 201}, {"title": "a", "b": 1}]
    + [{"title": "a", "short": "a/b"}, {"title": "a", "short": ""}],
    ids=repr,
)
async def test_a_thread_that_does_not_fit_is_not_opened(
    body: dict[str, Any], api: AsyncClient, project: UUID
) -> None:
    url = f"/api/projects/{project}/threads"
    assert (await api.post(url, json=body)).status_code == 422
    (only,) = (await api.get(url)).json()
    assert only["kind"] == "console"


async def test_a_closed_thread_takes_no_run(
    api: AsyncClient, thread: UUID, threads: Threads, work: Work, states: States
) -> None:
    first = await threads.enter(thread, "a")
    await threads.enter(thread, "b")
    url = f"/api/threads/{thread}"
    assert (await api.post(f"{url}/close")).json()["state"] == "closed"
    answer = await api.post(f"{url}/runs", json={"task": "c"})
    assert (answer.status_code, answer.json()) == (
        409,
        {"detail": "The thread is closed."},
    )
    # What waits in it still has its turn.
    family = await work(first)
    await family.finish(family.root)
    assert await states(thread) == [FINISHED, OPENED]


async def test_the_line_is_used_through_the_api(
    api: AsyncClient, thread: UUID, begin_run: BeginRun
) -> None:
    url = f"/api/threads/{thread}/runs"
    first, second = [
        (await api.post(url, json={"task": one, "type": "reader"})).json()
        for one in "ab"
    ]
    assert (first["thread_id"], first["place"]) == (str(thread), 1)
    assert (second["state"], second["place"]) == ("waiting", 2)
    (agent,) = (await api.get(f"/api/runs/{second['id']}/agents")).json()
    assert agent["type"] == "reader"
    unread: dict[str, Any] = {
        "answer": None,
        "failure": None,
        "summary": None,
        "folds_to": None,
        "conversation": None,
        "keep": None,
        "messages_not_taken": [],
        "notices": [],
        "files": [],
        "attachments": [],
    }
    assert (await api.get(url)).json() == [first | unread, second | unread]
    alone = await begin_run("c")
    listed = (await api.get("/api/runs")).json()
    assert [one["id"] for one in listed] == [str(alone), second["id"], first["id"]]
    assert listed[0]["thread_id"] not in (None, str(thread))

    await api.post(f"/api/runs/{first['id']}/stop")
    released = await api.post(f"/api/threads/{thread}/go-on")
    assert (released.status_code, released.json()["held_by"]) == (200, None)
    assert (await api.get(url)).json()[1]["state"] == "opened"


async def test_a_run_that_does_not_fit_is_not_entered(
    api: AsyncClient, thread: UUID
) -> None:
    url = f"/api/threads/{thread}/runs"
    for body in ({"task": " "}, {"task": "a", "type": "writer"}):
        assert (await api.post(url, json=body)).status_code == 422
    assert (await api.get(url)).json() == []


async def test_what_is_unknown_and_who_comes_from_elsewhere_is_refused(
    api: AsyncClient, project: UUID, thread: UUID
) -> None:
    changes: list[tuple[str, UUID, dict[str, str] | None]] = [
        ("/api/projects/{}/threads", project, {"title": "a"}),
        ("/api/threads/{}/runs", thread, {"task": "a"}),
        ("/api/threads/{}/close", thread, None),
        ("/api/threads/{}/bring-in", thread, None),
        ("/api/threads/{}/go-on", thread, None),
    ]
    for path, known, body in changes:
        assert (await api.post(path.format(uuid4()), json=body)).status_code == 404
        other = {"Origin": "https://other.example"}
        answer = await api.post(path.format(known), json=body, headers=other)
        assert answer.status_code == 403
    for path in ("/api/projects/{}/threads", "/api/threads/{}", "/api/threads/{}/runs"):
        assert (await api.get(path.format(uuid4()))).status_code == 404
    first, _ = (await api.get(f"/api/projects/{project}/threads")).json()
    assert (first["id"], first["state"]) == (str(thread), "open")
