"""The coordinator checks a result, and a person decides on it."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.console import (
    AddTask,
    AskConsole,
    CloseThread,
    ConsoleRequest,
    Done,
    ListThreads,
    Mode,
    OpenThread,
)
from benethos_officina_common.messaging.requests_to_merge import Requested
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import BringIn, BroughtIn
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.line import MAX_NOTICE_RUNS
from benethos_officina_server.domain.runs.live import Change, Changes, Live
from given_messages import usual
from given_runs import open_as_coordinator

ONE = "0a" * 20
PAGE = "https://git.example/team/parking/pulls/7"
# A project whose results move the branch that threads start from, one whose results
# become requests to merge, one with a repository that nothing moves, and one without.
AT_HOME = {"makes_repository": True}
WITH_SERVER = {
    "repository": "parking",
    "remote": "https://git.example/team/parking.git",
    "git_server": "forgejo",
}
MOVES_NOTHING = {"repository": "parking"}
NO_REPOSITORY: dict[str, Any] = {}
TAKE = CloseThread(thread="count-cars", take_result=True)
GIVE_UP = CloseThread(thread="count-cars", take_result=False)


@pytest.fixture
def catalog() -> Catalog:
    """The types of the repository. None of them brings a result and the start together.

    So a result stays beside a start that moved on, and nobody is at it.
    """
    known = read_catalog(Path(__file__).resolve().parents[3] / "config")
    workflows = [one for one in known.workflows if one.name != "bring-together"]
    return Catalog(known.types, workflows, known.checks)


class Scene:
    """A project whose coordinator is at work, moved by hand."""

    def __init__(
        self, yard: Any, console: UUID, family: Any, requests: Console, results: Results
    ) -> None:
        self.yard = yard
        self.console = console
        self.family = family
        self._requests = requests
        self._results = results
        self._step = 2

    async def asks(self, request: ConsoleRequest) -> str:
        """Let the coordinator ask for something. Return what it is told."""
        self._step += 2
        call = AskConsole(
            agent_id=self.family.root,
            turn=self.family.turn_of(self.family.root),
            step=self._step,
            call_id="a",
            request=request,
        )
        answer = await self._requests.ask(call)
        assert isinstance(answer, Done | NotAllowed), answer
        return answer.text if isinstance(answer, Done) else answer.reason

    async def thread(self, commit: str | None = ONE) -> UUID:
        """Let the coordinator open a thread, and let a run of it leave a commit."""
        await self.asks(OpenThread(title="Count cars", task="Count them."))
        path = f"/api/projects/{self.yard.project_id}/threads"
        threads = (await self.yard.api.get(path)).json()
        found = next(UUID(one["id"]) for one in threads if one["short"] == "count-cars")
        await self.ends(found)
        await self.yard.run(found, commit)
        return found

    async def ends(self, thread: UUID) -> None:
        """Let the last run of a thread finish. It leaves no commit."""
        family = await self.yard.begin_last(thread)
        await family.finish(family.root)

    async def checked(self, commit: str | None = ONE) -> UUID:
        """The same, and it finds the result right."""
        thread = await self.thread(commit)
        assert "a person confirms every result" in await self.asks(TAKE)
        return thread

    async def known(self, thread: UUID) -> Any:
        return (await self.yard.api.get(f"/api/threads/{thread}")).json()

    async def waiting(self) -> list[Any]:
        answer = await self.yard.api.get("/api/waiting/results")
        assert answer.status_code == 200
        return list(answer.json())

    async def brings_in(self, state: str, task: BringIn | None = None) -> None:
        """Let a worker answer to a task to bring a result in, or to the new one."""
        if task is None:
            (task,) = await self.yard.handed_out()
        fields = {"task": task.id, "state": state, "branch": "main"}
        said = BroughtIn.model_validate(usual(BroughtIn) | fields)
        await self._results.brought_in(said)

    async def told(self) -> list[tuple[str, str]]:
        """Return what the server told the coordinator beside the ends of runs."""
        runs = await self.yard.api.get(f"/api/threads/{self.console}/runs")
        return [
            (one["reason"], one["text"])
            for run in runs.json()
            for one in run["notices"]
            if one["reason"] != "finished"
        ]


SceneOf = Callable[..., Awaitable[Scene]]


@pytest.fixture
def scene_of(
    yard_of: Callable[..., Awaitable[Any]],
    threads: Threads,
    work: Callable[[UUID], Awaitable[Any]],
    console_requests: Console,
    results: Results,
) -> SceneOf:
    """A project where a person confirms each result, unless a test says otherwise."""

    async def scene(**fields: Any) -> Scene:
        yard = await yard_of(**({"results": Mode.MANUAL} | fields))
        (console,) = await threads.of_project(yard.project_id)
        family = await work(await threads.enter(console.id, "How many cars are there?"))
        return Scene(yard, console.id, family, console_requests, results)

    return scene


async def test_a_checked_result_waits_for_a_person(scene_of: SceneOf) -> None:
    scene = await scene_of(**WITH_SERVER)
    thread = await scene.thread()
    assert await scene.waiting() == []
    text = await scene.asks(TAKE)
    assert "its result waits for a person now" in text
    assert text.endswith("You get a notice once the person has decided.")
    known = await scene.known(thread)
    assert (known["state"], known["result"]) == ("open", None)
    (one,) = await scene.waiting()
    assert one == {
        "thread_id": str(thread),
        "thread": "Count cars",
        "project_id": str(scene.yard.project_id),
        "project": "parking",
        "result_state": "to_confirm",
        "reason": None,
        "said": None,
        "checked_in": str(scene.family.run_id),
        "moves_work": True,
        "git_server": "forgejo",
        "since": known["checked_at"],
    }
    assert known["checked_in"] == one["checked_in"]
    # Nothing of it is on its way, and the coordinator knows that it waits.
    assert await scene.yard.handed_out() == []
    listed = await scene.asks(ListThreads())
    assert "You checked its result, and it waits for a person to confirm it." in listed
    # Asked once more, it waits since the first time.
    assert "its result waits for a person already" in await scene.asks(TAKE)
    assert await scene.waiting() == [one]


async def test_a_checked_result_counts_among_what_needs_a_person(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(**AT_HOME)
    await scene.checked()
    await scene.yard.thread("Count bicycles")
    found = (await scene.yard.api.get("/api/overview/projects")).json()
    (project,) = found["projects"]
    numbers = ("results_waiting", "threads_waiting")
    assert [project[one] for one in numbers] == [1, 1]
    assert project["standing"] == "needs_person"
    path = f"/api/projects/{scene.yard.project_id}/threads/page"
    page = (await scene.yard.api.get(path, params={"state": "waiting"})).json()
    assert [(one["title"], one["standing"]) for one in page["threads"]] == [
        ("Count cars", "to_confirm")
    ]


@pytest.mark.parametrize(
    ("fields", "commit", "moves_work"),
    [
        (AT_HOME, ONE, True),
        (WITH_SERVER, ONE, True),
        # The run left no work, or the project wants it nowhere.
        (AT_HOME, None, False),
        (WITH_SERVER, None, False),
        (MOVES_NOTHING, ONE, False),
        (NO_REPOSITORY, None, False),
    ],
)
async def test_an_entry_says_whether_work_goes_somewhere(
    fields: dict[str, Any], commit: str | None, moves_work: bool, scene_of: SceneOf
) -> None:
    scene = await scene_of(**fields)
    await scene.checked(commit)
    (one,) = await scene.waiting()
    assert (one["moves_work"], one["git_server"]) == (
        moves_work,
        fields.get("git_server"),
    )


async def test_a_result_that_is_not_final_is_no_result_to_confirm(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(**AT_HOME)
    await scene.asks(OpenThread(title="Count cars", task="Count them."))
    assert "not final" in await scene.asks(TAKE)
    assert await scene.waiting() == []


@pytest.mark.parametrize("by_person", [True, False])
async def test_a_further_task_takes_it_back(by_person: bool, scene_of: SceneOf) -> None:
    scene = await scene_of(**AT_HOME)
    thread = await scene.checked()
    if by_person:
        path = f"/api/threads/{thread}/runs"
        answer = await scene.yard.api.post(path, json={"task": "Count the red ones."})
        assert answer.is_success, answer.text
    else:
        await scene.asks(AddTask(thread="count-cars", task="Count the red ones."))
    assert await scene.waiting() == []
    known = await scene.known(thread)
    assert (known["checked_at"], known["checked_in"]) == (None, None)
    # Once that is done, it can be put before the person again.
    await scene.ends(thread)
    await scene.asks(TAKE)
    assert len(await scene.waiting()) == 1


async def test_a_result_to_confirm_is_none_that_stays_on_its_branch(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(**WITH_SERVER)
    thread = await scene.checked()
    for path in ("leave-result", "bring-in"):
        answer = await scene.yard.api.post(f"/api/threads/{thread}/{path}")
        assert answer.status_code == 409
    assert len(await scene.waiting()) == 1


async def test_an_archived_project_has_nothing_to_confirm(
    scene_of: SceneOf, projects: Projects
) -> None:
    scene = await scene_of(notices=False, **AT_HOME)
    thread = await scene.checked()
    await scene.family.finish(scene.family.root)
    await projects.change(scene.yard.project_id, notices=True)
    url = f"/api/projects/{scene.yard.project_id}"
    assert (await scene.yard.api.post(f"{url}/archive")).status_code == 200
    assert await scene.waiting() == []
    assert (await scene.yard.api.post(f"{url}/take-back")).status_code == 200
    assert len(await scene.waiting()) == 1
    # A thread can be closed in the archive. That begins no run of the coordinator.
    assert (await scene.yard.api.post(f"{url}/archive")).status_code == 200
    await scene.yard.close(thread, take=False)
    assert await scene.told() == []


async def test_the_coordinator_gives_a_thread_up_by_itself(scene_of: SceneOf) -> None:
    scene = await scene_of(**AT_HOME)
    thread = await scene.checked()
    assert "The thread is closed." in await scene.asks(GIVE_UP)
    assert await scene.waiting() == []
    assert not (await scene.yard.result(thread))["taken"]
    # It did that itself, so nobody has to tell it.
    assert await scene.told() == []


async def test_without_notices_the_coordinator_is_promised_none(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(notices=False, **AT_HOME)
    thread = await scene.thread()
    assert "notice" not in await scene.asks(TAKE)
    await scene.yard.close(thread)
    await scene.brings_in("brought_in")
    assert await scene.told() == []


SAVED = (
    "The project has no repository. What its agents saved stays in the files of the"
    " project, and new threads find it there."
)
STAYS = "The thread stays closed. A person can ask for it again on its page."


@pytest.mark.parametrize(
    ("fields", "take", "text"),
    [
        (NO_REPOSITORY, True, f"Its result was taken. {SAVED}"),
        (NO_REPOSITORY, False, f"Its result was not taken. {SAVED}"),
        (
            MOVES_NOTHING,
            True,
            "Its result was taken. The project does not move the branch that new"
            " threads start from. So a new thread does not find the result there.",
        ),
        (
            AT_HOME,
            False,
            "Its result was not taken. New threads do not start with it.",
        ),
    ],
)
async def test_the_coordinator_hears_at_once_what_moves_nothing(
    fields: dict[str, Any], take: bool, text: str, scene_of: SceneOf
) -> None:
    scene = await scene_of(**fields)
    thread = await scene.checked(None if fields == NO_REPOSITORY else ONE)
    await scene.yard.close(thread, take)
    assert await scene.told() == [("closed", text)]
    assert await scene.waiting() == []


async def test_the_coordinator_hears_that_later_work_alone_was_given_up(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(**AT_HOME)
    thread = await scene.checked()
    await scene.yard.close(thread)
    await scene.brings_in("brought_in")
    opened = await scene.yard.api.post(f"/api/threads/{thread}/reopen")
    assert opened.json()["taken_before"]["counts_to"] == 2
    await scene.yard.run(thread, ONE)
    await scene.yard.close(thread, take=False)
    text = "What came after run 2 was not taken. New threads do not start with it."
    assert (await scene.told())[-1] == ("closed", text)


@pytest.mark.parametrize(
    ("state", "reason", "text"),
    [
        (
            "brought_in",
            "closed",
            "Its result was taken. New threads start with its result.",
        ),
        (
            "in_use",
            "stayed_out",
            "Its result was not brought in. The branch that new threads start from is"
            f" in use in the repository. {STAYS}",
        ),
        (
            "failed",
            "stayed_out",
            f"Its result was not brought in, since no worker could do it. {STAYS}",
        ),
        (
            "beside",
            "stayed_out",
            "Its result was not brought in. The start of new threads holds other work,"
            f" and there is no type of agent that brings both together. {STAYS}",
        ),
    ],
)
async def test_the_coordinator_hears_what_a_worker_did_with_a_result(
    state: str, reason: str, text: str, scene_of: SceneOf
) -> None:
    scene = await scene_of(**AT_HOME)
    thread = await scene.checked()
    await scene.yard.close(thread)
    # The start does not hold it yet. So a next thread would begin without it.
    assert await scene.told() == []
    await scene.brings_in(state)
    assert await scene.told() == [(reason, text)]


@pytest.mark.parametrize("fields", [AT_HOME, WITH_SERVER])
async def test_the_coordinator_hears_of_a_result_that_left_no_work(
    fields: dict[str, Any], scene_of: SceneOf
) -> None:
    scene = await scene_of(**fields)
    await scene.yard.close(await scene.checked(None))
    text = "Its result was taken. It left nothing to bring in."
    assert await scene.told() == [("closed", text)]


async def test_the_coordinator_gets_the_address_of_a_request(scene_of: SceneOf) -> None:
    scene = await scene_of(**WITH_SERVER)
    thread = await scene.checked()
    await scene.yard.close(thread)
    assert await scene.told() == []
    made = Requested(commit=ONE, number=7, address=PAGE, missing=None)
    await scene.yard.end(await scene.yard.begin_last(thread), None, made, "Made.")
    ((reason, text),) = await scene.told()
    assert reason == "closed"
    assert text == (
        "Its result was taken. A request to merge its result was made at the Git"
        f" server. What became of it there is not known here. Its address is {PAGE}."
        " A new thread finds the result once somebody merged it there."
    )


async def test_later_work_of_the_coordinator_waits_for_a_person_too(
    scene_of: SceneOf,
) -> None:
    """A further task opens the thread again. Nothing goes to the Git server by that."""
    scene = await scene_of(**WITH_SERVER)
    thread = await scene.checked()
    await scene.yard.close(thread)
    made = Requested(commit=ONE, number=7, address=PAGE, missing=None)
    await scene.yard.end(await scene.yard.begin_last(thread), None, made, "Made.")
    task = AddTask(thread="count-cars", task="Count the red ones too.")
    assert "The thread is open again." in await scene.asks(task)
    await scene.ends(thread)
    await scene.yard.run(thread, "0b" * 20)
    assert "its result waits for a person now" in await scene.asks(TAKE)
    known = await scene.known(thread)
    assert (known["state"], known["result"]) == ("open", None)
    assert known["taken_before"]["request_to_merge"]["number"] == 7
    assert [one["thread_id"] for one in await scene.waiting()] == [str(thread)]
    runs = (await scene.yard.api.get(f"/api/threads/{thread}/runs")).json()
    purposes = [one["purpose"] for one in runs]
    assert purposes == [None, None, "request_to_merge", None, None]


async def test_the_coordinator_reads_that_a_person_closed_the_thread(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(**AT_HOME)
    thread = await scene.checked()
    await scene.family.finish(scene.family.root)
    # The run that tells of the end of the thread has begun. The next one waits.
    before = await scene.yard.begin_last(scene.console)
    await scene.yard.close(thread)
    await scene.brings_in("brought_in")
    await before.finish(before.root)
    told = await (await scene.yard.begin_last(scene.console)).briefing()
    assert told.console.notices == (
        "Thread count-cars: Count cars. Opened by you. A person closed it:\n"
        "Its result was taken. New threads start with its result."
    )


@pytest.mark.parametrize("mode", [Mode.AUTO, Mode.AI])
async def test_it_hears_the_same_where_it_confirms_by_itself(
    mode: Mode, scene_of: SceneOf
) -> None:
    scene = await scene_of(**AT_HOME, results=mode)
    thread = await scene.thread()
    await scene.yard.close(thread, take=False)
    ((reason, _),) = await scene.told()
    assert reason == "closed"


async def test_it_hears_nothing_of_what_it_took_itself_unless_it_stays_out(
    scene_of: SceneOf,
) -> None:
    scene = await scene_of(**AT_HOME, results=Mode.AUTO)
    await scene.thread()
    assert "The thread is closed." in await scene.asks(TAKE)
    await scene.brings_in("in_use")
    ((reason, text),) = await scene.told()
    assert (reason, text.endswith(STAYS)) == ("stayed_out", True)


@pytest.mark.parametrize("asked_again", [True, False])
async def test_it_hears_nothing_of_a_result_that_is_on_its_way_again(
    asked_again: bool, scene_of: SceneOf
) -> None:
    """A person was faster. The run that was to begin for it costs nothing then."""
    scene = await scene_of(**AT_HOME, results=Mode.AUTO)
    thread = await scene.thread()
    await scene.asks(TAKE)
    (task,) = await scene.yard.handed_out()
    await scene.family.finish(scene.family.root)
    at_work = await scene.yard.begin_last(scene.console)
    await scene.brings_in("in_use", task)
    if asked_again:
        again = await scene.yard.api.post(f"/api/threads/{thread}/bring-in")
        assert again.status_code == 200
    await at_work.finish(at_work.root)
    runs = (await scene.yard.api.get(f"/api/threads/{scene.console}/runs")).json()
    assert [one["reason"] for one in runs[-1]["notices"]] == ["stayed_out"]
    assert runs[-1]["state"] == ("stopped" if asked_again else "opened")


@pytest.mark.parametrize("closed_again", [True, False])
async def test_it_hears_nothing_of_a_thread_that_is_open_again(
    closed_again: bool, scene_of: SceneOf
) -> None:
    scene = await scene_of(**MOVES_NOTHING)
    thread = await scene.checked()
    await scene.family.finish(scene.family.root)
    at_work = await scene.yard.begin_last(scene.console)
    await scene.yard.close(thread)
    opened = await scene.yard.api.post(f"/api/threads/{thread}/reopen")
    # Nobody has to confirm it before the coordinator checks it anew.
    assert (opened.json()["state"], opened.json()["checked_at"]) == ("open", None)
    assert await scene.waiting() == []
    if closed_again:
        await scene.yard.close(thread)
    await at_work.finish(at_work.root)
    runs = (await scene.yard.api.get(f"/api/threads/{scene.console}/runs")).json()
    assert {one["reason"] for one in runs[-1]["notices"]} == {"closed"}
    assert runs[-1]["state"] == ("opened" if closed_again else "stopped")


async def test_it_hears_nothing_of_a_thread_that_it_has_nothing_to_do_with(
    scene_of: SceneOf, results: Results
) -> None:
    scene = await scene_of(**AT_HOME)
    for state in ("brought_in", "in_use"):
        thread = await scene.yard.thread(f"Paint {state}")
        await scene.yard.run(thread, ONE)
        await scene.yard.close(thread)
        await scene.brings_in(state)
    given_up = await scene.yard.thread("Paint it red")
    await scene.yard.run(given_up, ONE)
    await scene.yard.close(given_up, take=False)
    assert await scene.told() == []


@pytest.mark.parametrize(
    "request_", [TAKE, AddTask(thread="count-cars", task="Count the red ones.")]
)
async def test_a_thread_of_a_person_can_become_one_of_the_coordinator(
    request_: ConsoleRequest, scene_of: SceneOf
) -> None:
    """It checked the result, or it entered a task in the thread."""
    scene = await scene_of(**AT_HOME)
    thread = await scene.yard.thread("Count cars")
    await scene.yard.run(thread, ONE)
    await scene.asks(request_)
    if isinstance(request_, AddTask):
        await scene.ends(thread)
    await scene.yard.close(thread, take=False)
    ((reason, _),) = await scene.told()
    assert reason == "closed"


async def test_a_decision_of_a_person_sets_the_count_of_notices_back(
    scene_of: SceneOf, threads: Threads, database: Database
) -> None:
    """A coordinator goes on as long as a person takes part, in the console or not."""
    scene = await scene_of(**AT_HOME)
    thread = await scene.checked()
    await scene.family.finish(scene.family.root)
    for number in range(MAX_NOTICE_RUNS - 1):
        before = await scene.yard.begin_last(scene.console)
        project, title = scene.yard.project_id, f"Paint {number}"
        await scene.yard.run(await open_as_coordinator(database, project, title))
        await before.finish(before.root)
    assert (await threads.one(scene.console)).notice_runs == MAX_NOTICE_RUNS
    last = await scene.yard.begin_last(scene.console)
    await last.finish(last.root)
    await scene.yard.close(thread, take=False)
    console = await threads.one(scene.console)
    assert (console.held, console.notice_runs) == (False, 1)


async def _hears_that_something_waits(changes: Changes) -> None:
    async with asyncio.timeout(10):
        while await changes.next() != Change("waiting"):
            pass


async def test_an_open_page_hears_of_a_check_and_of_the_decision(
    scene_of: SceneOf, live: Live
) -> None:
    scene = await scene_of(**AT_HOME)
    thread = await scene.thread()
    with live.changes() as changes:
        await changes.begin()
        await scene.asks(TAKE)
        await _hears_that_something_waits(changes)
        await scene.yard.close(thread)
        await _hears_that_something_waits(changes)
