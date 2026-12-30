"""A thread at rest offers its points to its project, and the coordinator decides."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from agent_xt_common.descriptions.agent_types import CONSOLE_TOOLS, AgentType
from agent_xt_common.messaging.console import AskConsole, CloseThread, Done
from agent_xt_common.messaging.memory import (
    FindingOutcome,
    LeavePoints,
    ListPoints,
    ListUndecided,
    MarkOutOfDate,
    PointKind,
    ReadPoint,
    SearchMemory,
    SetOutcome,
    TakeInPoint,
)
from agent_xt_common.messaging.turns import Briefing
from agent_xt_common.states import PointAuthor, PointLevel, PointState
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.console.requests import Console
from agent_xt_server.domain.points.decisions import Decision, block
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.domain.runs.runs import Runs
from agent_xt_server.shared.memory import Change, NewPoint, Point

OFFERED = ListPoints(level="offered", point_kind=None, after=None)
OF_PROJECT = ListPoints(level="project", point_kind=None, after=None)


@pytest.fixture
def catalog(memory_types: list[AgentType]) -> Catalog:
    """The coordinator has the tools of a console too."""
    types = [
        one.model_copy(update={"tools": (*one.tools, *CONSOLE_TOOLS)})
        if one.name == "coordinator"
        else one
        for one in memory_types
    ]
    return Catalog(types)


class Memories:
    """A project whose threads leave points and whose console decides on them."""

    def __init__(
        self,
        database: Database,
        threads: Threads,
        work: Any,
        marking_of: Callable[[Any], Any],
        console: UUID,
        project_id: UUID,
    ) -> None:
        self.database = database
        self._threads = threads
        self.work = work
        self.marking_of = marking_of
        self._console = console
        self.project_id = project_id

    async def thread(self, title: str = "Fees") -> UUID:
        return UUID(str((await self._threads.open(self.project_id, title, None)).id))

    async def begin(self, thread_id: UUID, *, go_on: bool = False) -> Any:
        run_id = await self._threads.enter(thread_id, "a", go_on=go_on)
        return self.marking_of(await self.work(run_id))

    async def leave(
        self, thread_id: UUID, *texts: str, go_on: bool = False
    ) -> list[int]:
        """Let a run mark points and end. Return the numbers of the offers."""
        before = {one.id for one in await self.entries()}
        run = await self.begin(thread_id, go_on=go_on)
        for text in texts:
            await run.mark(text=text)
        await run.family.finish(run.root)
        return [one.id for one in await self.entries() if one.id not in before]

    async def coordinate(self) -> tuple[Any, str]:
        """Begin the run of the console that is next. Return it and what it is told.

        Its first turn is lost, and the second one is told the same.
        """
        line = await self._threads.runs(self._console)
        waits = [one.id for one in line if one.state == "opened"]
        run_id = waits[0] if waits else await self._threads.enter(self._console, "b")
        family = await self.work(run_id)
        briefing = await family.begin(family.root)
        assert isinstance(briefing, Briefing)
        assert briefing.console is not None
        return self.marking_of(family), briefing.console.points or ""

    async def entries(self) -> list[Point]:
        async with self.database.transaction() as data:
            return await data.points.of_project(self.project_id)

    async def entry(self, number: int) -> tuple[Point, list[Change]]:
        async with self.database.transaction() as data:
            point = await data.points.one(number)
            assert point is not None
            return point, await data.points.changes_of(number)

    async def of_thread(self, thread_id: UUID) -> list[Point]:
        async with self.database.transaction() as data:
            return await data.points.of_thread(thread_id)

    async def states(self, thread_id: UUID) -> set[PointState]:
        return {one.state for one in await self.of_thread(thread_id)}


@pytest.fixture
async def project(
    database: Database,
    projects: Projects,
    threads: Threads,
    work: Any,
    marking_of: Callable[[Any], Any],
    console: UUID,
) -> Memories:
    project_id = (await threads.one(console)).project_id
    return Memories(database, threads, work, marking_of, console, project_id)


def _take(point: int, **fields: Any) -> TakeInPoint:
    given = {"text": None, "reason": "It holds everywhere.", "replaces": None}
    return TakeInPoint(point=point, **given | fields)


def _leave(*points: int) -> LeavePoints:
    return LeavePoints(points=points, reason="It holds for one task.")


async def test_the_coordinator_gets_what_a_thread_offers_and_decides(
    project: Memories,
) -> None:
    thread_id = await project.thread()
    first, second, third = await project.leave(thread_id, "One.", "Two.", "Three.")
    coordinator, told = await project.coordinate()
    heading, *lines = told.splitlines()
    assert heading == "These points are offered to the memory of the project:"
    assert [line.partition(",")[0] for line in lines] == [
        f"- {one}" for one in (first, second, third)
    ]
    assert 'in run 1 of the thread "Fees"' in lines[0]
    assert "Two." in await coordinator.told(OFFERED)
    assert "Two." in await coordinator.told(ReadPoint(point=second))

    said = await coordinator.told(_take(first, text="Number one."))
    assert said == f"Point {first} is in the memory of the project."
    await coordinator.told(_leave(second))
    entry, steps = await project.entry(first)
    assert (entry.state, entry.text) == (PointState.IN_USE, "Number one.")
    assert [one.what.value for one in steps] == ["offered", "put_to_use"]
    assert (steps[-1].by, steps[-1].agent_id) == (
        PointAuthor.COORDINATOR,
        coordinator.root,
    )
    assert steps[-1].before["text"] == "One."
    left, _ = await project.entry(second)
    assert left.state == PointState.LEFT_OUT
    # The thread keeps what was left out.
    assert {one.state for one in await project.of_thread(thread_id)} == {
        PointState.IN_USE
    }

    undecided = await coordinator.told(ListUndecided())
    assert undecided == f"- {third}, fact: Three."
    # The first decision holds.
    again = await coordinator.refused(_take(second))
    assert again == (
        f"It was decided on point {second} already. It was left out, by you. The reason"
        " was: It holds for one task."
    )
    assert "was taken in" in await coordinator.refused(_leave(third, first))
    assert (await project.entry(third))[0].state == PointState.OFFERED

    # An agent of another thread reads what is in use, and nothing that is offered.
    reader = await project.begin(await project.thread("Gates"))
    listed = await reader.told(OF_PROJECT)
    assert "Number one." in listed
    assert "Three." not in listed
    assert "that you read" in await reader.refused(OFFERED)
    assert "can read" in await reader.refused(ReadPoint(point=third))
    assert "hands you a point" in await reader.refused(_take(third))
    assert "Only the coordinator" in await reader.refused(
        MarkOutOfDate(point=first, reason="No.")
    )


async def test_a_later_run_is_told_how_many_are_open_and_not_the_points_again(
    project: Memories,
) -> None:
    thread_id = await project.thread()
    await project.leave(thread_id, "One.", "Two.")
    coordinator, told = await project.coordinate()
    assert "One." in told
    await coordinator.family.finish(coordinator.root)
    later, told = await project.coordinate()
    assert told.startswith("Points from before that nobody decided on yet: 2.")
    assert "One." not in told
    # It is not reminded of what an earlier run left open. It can still decide.
    assert await later.told(ListUndecided()) == ""
    assert "One." in await later.told(OFFERED)


async def test_many_offers_are_cut_and_counted(
    project: Memories, marking_of: Callable[[Any], Any]
) -> None:
    thread_id = await project.thread()
    async with project.database.transaction() as data:
        for _ in range(20):
            point = NewPoint(
                level=PointLevel.THREAD,
                project_id=project.project_id,
                thread_id=thread_id,
                kind=PointKind.FACT,
                text="a" * 600,
            )
            await data.points.add(point)
    assert len(await project.leave(thread_id)) == 20
    _, told = await project.coordinate()
    assert len(told) < 8_200
    assert "more are left out here. list_points and read_point show them." in told


async def test_nothing_is_offered_before_the_thread_rests(
    project: Memories, threads: Threads
) -> None:
    thread_id = await project.thread()
    run = await project.begin(thread_id)
    await run.mark(text="One.")
    await threads.enter(thread_id, "The next one.")
    await run.family.finish(run.root)
    assert await project.entries() == []
    assert len(await project.of_thread(thread_id)) == 1
    waiting = (await threads.runs(thread_id))[-1]
    last = project.marking_of(await project.work(waiting.id))
    # A run that failed holds the line, and the thread rests too.
    await last.family.fail(last.root)
    (offer,) = await project.entries()
    assert offer.state == PointState.OFFERED
    # Nothing is offered a second time.
    assert await project.leave(thread_id, go_on=True) == []


async def test_a_dropped_finding_stays_in_its_thread(project: Memories) -> None:
    thread_id = await project.thread()
    run = await project.begin(thread_id)
    child = await run.spawn("all")
    taste = await run.mark(child, point_kind=PointKind.FINDING, text="Ugly.")
    wrong = await run.mark(child, point_kind=PointKind.FINDING, text="Wrong.")
    await run.family.finish(child)
    dropped = FindingOutcome.DROPPED
    await run.told(SetOutcome(point=taste, outcome=dropped, reason="Taste."))
    await run.told(_take(wrong))
    await run.family.finish(run.root)
    assert len(await project.of_thread(thread_id)) == 2
    assert [one.text for one in await project.entries()] == ["Wrong."]


async def test_a_correction_in_the_thread_reaches_the_offer_and_the_entry(
    project: Memories,
) -> None:
    thread_id = await project.thread()
    taken, still_open = await project.leave(thread_id, "Two gates.", "Red gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(taken))
    of_thread = {one.text: one.id for one in await project.of_thread(thread_id)}
    await coordinator.family.finish(coordinator.root)

    run = await project.begin(thread_id)
    await run.mark(text="Three gates.", corrects=of_thread["Two gates."])
    await run.mark(text="Blue gates.", corrects=of_thread["Red gates."])
    await run.family.finish(run.root)
    # Nobody decided on this one, so its offer is out of date with its point.
    assert (await project.entry(still_open))[0].state == PointState.OUT_OF_DATE
    assert (await project.entry(taken))[0].state == PointState.IN_USE
    three, blue = [one for one in await project.entries() if one.id > still_open]
    assert (three.corrects, blue.corrects) == (taken, None)

    coordinator, told = await project.coordinate()
    assert f"it takes the place of entry {taken}." in told
    said = await coordinator.told(_take(three.id))
    assert said.endswith(f"Point {taken} is out of date.")
    old, steps = await project.entry(taken)
    assert (old.state, old.replaced_by) == (PointState.OUT_OF_DATE, three.id)
    assert steps[-1].what == "replaced"


async def test_an_entry_that_loses_its_place_takes_the_point_of_its_thread_along(
    project: Memories,
) -> None:
    thread_id = await project.thread()
    first, second = await project.leave(thread_id, "Two gates.", "Red gates.")
    other = await project.leave(await project.thread("Gates"), "Three gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(first))
    await coordinator.told(_take(second))
    assert "no entry" in await coordinator.refused(_take(other[0], replaces=other[0]))
    await coordinator.told(_take(other[0], replaces=first))
    await coordinator.told(MarkOutOfDate(point=second, reason="Painted."))
    gone = MarkOutOfDate(point=second, reason="Again.")
    assert "not in use any more" in await coordinator.refused(gone)
    points = await project.of_thread(thread_id)
    assert {one.state for one in points} == {PointState.OUT_OF_DATE}
    decisions = []
    for one in (first, points[0].id):
        decisions.append((await project.entry(one))[1][-1].decision)
    assert decisions[0] == decisions[1]
    assert "Three gates." in await coordinator.told(SearchMemory(words="gates"))
    assert "Red gates." not in await coordinator.told(SearchMemory(words="gates"))


async def test_what_a_person_blocked_is_not_offered_in_the_same_words(
    project: Memories,
) -> None:
    thread_id = await project.thread()
    (offer,) = await project.leave(thread_id, "Use the key of Ann.")
    async with project.database.transaction() as data:
        point = await data.points.lock(offer)
        assert point is not None
        await block(data, Decision(by=PointAuthor.PERSON), point)
    assert {one.state for one in await project.of_thread(thread_id)} == {
        PointState.BLOCKED
    }
    other = await project.thread("Gates")
    (again,) = await project.leave(other, "use the  KEY of\nAnn.")
    entry, steps = await project.entry(again)
    assert entry.state == PointState.BLOCKED
    assert steps[-1].reason == f"Point {offer} says the same and is blocked."
    assert await project.states(other) == {PointState.BLOCKED}
    coordinator, told = await project.coordinate()
    assert "Ann" not in told
    for number in (offer, again):
        assert "No thread offers" in await coordinator.refused(_take(number))
        assert "can read" in await coordinator.refused(ReadPoint(point=number))


async def test_what_the_coordinator_marks_goes_into_the_project(
    project: Memories,
) -> None:
    (old,) = await project.leave(await project.thread(), "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.mark(text="Three gates.", corrects=old)
    await coordinator.mark(point_kind=PointKind.NOTE, text="Ask for the gates.")
    await coordinator.family.finish(coordinator.root)
    before, entry = await project.entries()
    assert (entry.text, entry.state) == ("Three gates.", PointState.IN_USE)
    assert (before.state, before.replaced_by) == (PointState.OUT_OF_DATE, entry.id)
    _, steps = await project.entry(entry.id)
    assert [(one.what.value, one.by.value) for one in steps] == [
        ("handed_on", "server"),
        ("put_to_use", "coordinator"),
    ]


@pytest.mark.parametrize("stopped", [True, False])
async def test_what_a_coordinator_marked_that_did_not_finish_is_only_offered(
    project: Memories, runs: Runs, stopped: bool
) -> None:
    coordinator, _ = await project.coordinate()
    await coordinator.mark(text="Three gates.")
    if stopped:
        await runs.stop(coordinator.family.run_id)
    else:
        await coordinator.family.fail(coordinator.root)
    (offer,) = await project.entries()
    assert (offer.state, offer.for_person) == (PointState.OFFERED, False)
    _, told = await project.coordinate()
    assert "Three gates." in told


async def test_an_offer_names_the_entry_that_took_the_place_of_the_corrected_one(
    project: Memories,
) -> None:
    thread_id = await project.thread()
    (first,) = await project.leave(thread_id, "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(first))
    run = await project.begin(await project.thread("Gates"))
    await run.mark(text="Four gates.", corrects=first)
    await coordinator.mark(text="Three gates.", corrects=first)
    await coordinator.family.finish(coordinator.root)
    (_, newer) = await project.entries()
    await run.family.finish(run.root)
    coordinator, told = await project.coordinate()
    assert "takes the place" not in told
    assert (
        f"It corrects entry {first}, which is out of date. Entry {newer.id} took its"
        " place." in told
    )
    offer = (await project.entries())[-1]
    said = await coordinator.told(_take(offer.id, replaces=newer.id))
    assert said.endswith(f"Point {newer.id} is out of date.")


async def test_an_entry_says_that_its_work_is_not_there(
    project: Memories, console_requests: Console, projects: Projects, threads: Threads
) -> None:
    await projects.change(project.project_id, moves_start=True)
    thread_id = await project.thread()
    (offer,) = await project.leave(thread_id, "The gate opens with a card.")
    coordinator, told = await project.coordinate()
    await coordinator.told(_take(offer))
    reader = await project.begin(await project.thread("Gates"))
    for request in (OF_PROJECT, SearchMemory(words="card"), ReadPoint(point=offer)):
        said = await reader.told(request)
        assert "The result of its thread is not brought in yet." in said
    close = CloseThread(thread=(await threads.one(thread_id)).short, take_result=False)
    answer = await console_requests.ask(
        AskConsole(
            agent_id=coordinator.root, turn=2, step=2, call_id="c", request=close
        )
    )
    assert isinstance(answer, Done)
    assert f"\n- {offer}, fact: The gate opens with a card." in answer.text
    assert "Its thread was given up" in await reader.told(ReadPoint(point=offer))


async def test_a_person_reads_the_points_of_a_project(
    project: Memories, api: AsyncClient
) -> None:
    fees = await project.thread()
    one, two, three = await project.leave(fees, "Red gate.", "Blue gate.", "A car.")
    (four,) = await project.leave(await project.thread("Gates"), "Four gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(one))
    await coordinator.told(_leave(two))

    async def read(**query: Any) -> dict[str, Any]:
        address = f"/api/projects/{project.project_id}/points"
        answer = await api.get(address, params=query)
        assert answer.status_code == 200, answer.text
        page: dict[str, Any] = answer.json()
        return page

    def numbers(page: dict[str, Any]) -> list[int]:
        return [point["id"] for point in page["points"]]

    whole = await read()
    assert numbers(whole) == [four, three, two, one]
    assert whole["by_state"] == {
        "in_use": 1,
        "offered": 2,
        "out_of_date": 0,
        "left_out": 1,
        "blocked": 0,
    }
    entry = whole["points"][-1]
    assert (entry["level"], entry["work_missing"]) == ("project", None)
    assert entry["found_by"]["thread_id"] == str(fees)
    assert [step["what"] for step in entry["steps"]] == ["offered", "put_to_use"]
    first = await read(most=3)
    assert (numbers(first), first["older"]) == ([four, three, two], True)
    rest = await read(most=3, after=two)
    assert (numbers(rest), rest["older"]) == ([one], False)
    # The states are counted under the other filters, and the kinds too.
    offered = await read(state="offered", text=" GATE depend ")
    assert numbers(offered) == [four]
    offered = await read(state="offered", text="gate")
    assert (numbers(offered), offered["by_kind"]["fact"]) == ([four], 1)
    assert offered["by_state"]["left_out"] == 1
    assert numbers(await read(thread_id=str(fees), text="gate")) == [two, one]
    assert numbers(await read(kind="decision")) == []
    assert numbers(await read(pinned=True)) == []
    unknown = await api.get(f"/api/projects/{uuid4()}/points")
    assert unknown.status_code == 404


async def test_another_project_offers_nothing_here(
    project: Memories, projects: Projects, threads: Threads
) -> None:
    (offer,) = await project.leave(await project.thread(), "One.")
    other = await projects.enter(f"other-{uuid4()}")
    (console,) = await threads.of_project(other.id)
    family = await project.work(await threads.enter(console.id, "a task"))
    stranger = project.marking_of(family)
    assert await stranger.told(OFFERED) == "There is no point."
    assert "No thread offers" in await stranger.refused(_take(offer))
    assert "no entry" in await stranger.refused(
        MarkOutOfDate(point=offer, reason="No.")
    )
