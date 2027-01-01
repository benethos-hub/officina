"""A thread at rest offers its points to its project, and the coordinator decides."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import (
    MAX_OFFERED,
    AskConsole,
    CloseThread,
    Done,
    Mode,
)
from benethos_officina_common.messaging.memory import (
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
    WriteNote,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.wording import INFORMATION
from benethos_officina_server.domain.points.decisions import Decision, block
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.shared.memory import NewChange, NewPoint

OFFERED = ListPoints(level="offered", point_kind=None, after=None)
OF_PROJECT = ListPoints(level="project", point_kind=None, after=None)


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


def _take(point: int, **fields: Any) -> TakeInPoint:
    given = {"text": None, "reason": "It holds everywhere.", "replaces": None}
    return TakeInPoint(point=point, **given | fields)


def _leave(*points: int) -> LeavePoints:
    return LeavePoints(points=points, reason="It holds for one task.")


async def test_the_coordinator_gets_what_a_thread_offers_and_decides(
    project: Any,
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
    project: Any,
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
    project: Any, marking_of: Callable[[Any], Any]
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
    project: Any, threads: Threads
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


async def test_a_dropped_finding_stays_in_its_thread(project: Any) -> None:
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


async def test_a_finding_that_a_later_run_mended_is_no_offer_any_more(
    project: Any, live: Live
) -> None:
    thread_id = await project.thread()
    run = await project.begin(thread_id)
    child = await run.spawn("all")
    found = [
        await run.mark(child, point_kind=PointKind.FINDING, text=text)
        for text in ("It fails.", "It is slow.", "It is odd.")
    ]
    await run.family.finish(child)
    for number in found:
        await run.told(_take(number))
    await run.family.finish(run.root)
    offers = {one.text: one for one in await project.entries()}
    taken = offers["It is odd."]
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(taken.id))
    await coordinator.family.finish(coordinator.root)

    later = await project.begin(thread_id)
    for text in ("It fails.", "It is odd."):
        settled = SetOutcome(
            point=offers[text].made_from,
            outcome=FindingOutcome.SETTLED,
            reason="Mended.",
        )
        with live.changes() as changes:
            await later.told(settled)
            assert await changes.next() == Change(
                "memory", project_id=project.project_id
            )
    await later.family.finish(later.root)
    states = {one.text: one.state for one in await project.entries()}
    # What the coordinator took in stays. It is in use for every thread.
    assert states == {
        "It fails.": PointState.OUT_OF_DATE,
        "It is slow.": PointState.OFFERED,
        "It is odd.": PointState.IN_USE,
    }


async def _finding_in_use(project: Any, text: str) -> tuple[UUID, int, int]:
    """Let the coordinator take a finding in.

    Return the thread, the finding there and the entry.
    """
    thread_id = await project.thread()
    run = await project.begin(thread_id)
    await run.mark(point_kind=PointKind.FINDING, text=text)
    await run.family.finish(run.root)
    offer = (await project.entries())[-1]
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(offer.id))
    await coordinator.family.finish(coordinator.root)
    return thread_id, offer.made_from, offer.id


@pytest.mark.parametrize(
    ("mode", "asks"),
    [
        (Mode.AUTO, "Mark an entry as out of date when it does not hold any more:"),
        (Mode.MANUAL, "Tell the person:"),
    ],
)
@pytest.mark.parametrize("outcome", [FindingOutcome.SETTLED, FindingOutcome.DROPPED])
async def test_the_coordinator_hears_that_a_finding_it_took_in_is_over(
    outcome: FindingOutcome, mode: Mode, asks: str, project: Any, projects: Projects
) -> None:
    thread_id, finding, entry = await _finding_in_use(project, "It fails.")
    _, still_open, other = await _finding_in_use(project, "It is slow.")
    assert finding != still_open
    await projects.change(project.project_id, memory=mode)
    later = await project.begin(thread_id)
    await later.told(SetOutcome(point=finding, outcome=outcome, reason="Looked at."))
    await later.family.finish(later.root)

    said = (
        "These findings were settled or dropped in their thread since."
        f" {asks}\n- {entry}, finding (open): It fails."
    )
    # Each run is told until somebody acts.
    for _ in range(2):
        coordinator, told = await project.coordinate()
        assert said in told
        assert f"- {other}," not in told
        await coordinator.family.finish(coordinator.root)
    await projects.change(project.project_id, memory=Mode.AUTO)
    coordinator, _ = await project.coordinate()
    await coordinator.told(MarkOutOfDate(point=entry, reason="It was mended."))
    await coordinator.family.finish(coordinator.root)
    _, told = await project.coordinate()
    assert "in their thread since" not in told


async def test_what_the_coordinator_is_told_of_points_always_fits(
    project: Any, database: Database
) -> None:
    """Offers, findings that are over and what a person decided come at once."""
    thread_id, finding, _ = await _finding_in_use(project, "It fails.")
    long = {"text": "a" * 600, "reason": "b" * 300, "project_id": project.project_id}
    of_project = {**long, "level": PointLevel.PROJECT}
    async with database.transaction() as data:
        for _ in range(20):
            await data.points.add(
                NewPoint(kind=PointKind.FACT, state=PointState.OFFERED, **of_project)
            )
            decided = await data.points.add(
                NewPoint(kind=PointKind.FACT, state=PointState.LEFT_OUT, **of_project)
            )
            await data.points.add(
                NewPoint(
                    kind=PointKind.FINDING,
                    outcome=FindingOutcome.OPEN,
                    made_from=finding,
                    **of_project,
                )
            )
            asked = NewChange(
                point_id=decided,
                what=PointChange.ASKED,
                by=PointAuthor.COORDINATOR,
                decision=uuid4(),
                before={},
            )
            await data.points.change(asked, {"question": "Is it so?"})
    later = await project.begin(thread_id)
    settled = FindingOutcome.SETTLED
    await later.told(SetOutcome(point=finding, outcome=settled, reason="Mended."))
    await later.family.finish(later.root)
    _, told = await project.coordinate()
    assert 12_000 < len(told) <= MAX_OFFERED
    assert told.count("more are left out here.") == 3


async def test_a_correction_in_the_thread_reaches_the_offer_and_the_entry(
    project: Any,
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
    project: Any,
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
    project: Any,
) -> None:
    thread_id = await project.thread()
    (offer,) = await project.leave(thread_id, "Use the key of Ann.")
    async with project.database.transaction() as data:
        point = await data.points.lock(offer)
        assert point is not None
        await block(data, Decision(by=PointAuthor.PERSON, by_id=uuid4()), point)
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
    project: Any,
) -> None:
    (old,) = await project.leave(await project.thread(), "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.mark(text="Three gates.", corrects=old)
    await coordinator.told(WriteNote(text="Ask for the gates."))
    await coordinator.family.finish(coordinator.root)
    before, entry = await project.entries()
    assert (entry.text, entry.state) == ("Three gates.", PointState.IN_USE)
    assert (before.state, before.replaced_by) == (PointState.OUT_OF_DATE, entry.id)
    _, steps = await project.entry(entry.id)
    assert [(one.what.value, one.by.value) for one in steps] == [
        ("handed_on", "server"),
        ("put_to_use", "coordinator"),
    ]


async def test_a_mark_that_meets_a_newer_entry_is_only_offered(project: Any) -> None:
    (first,) = await project.leave(await project.thread(), "Two gates.")
    (newer,) = await project.leave(await project.thread("Gates"), "Three gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(first))
    mark = await coordinator.mark(text="Four gates.", corrects=first)
    await coordinator.told(_take(newer, replaces=first))
    await coordinator.family.finish(coordinator.root)
    offer = (await project.entries())[-1]
    assert (offer.made_from, offer.state) == (mark, PointState.OFFERED)
    _, told = await project.coordinate()
    assert f"Entry {newer} took its place." in told


async def test_a_mark_goes_into_use_when_nothing_has_the_place(project: Any) -> None:
    (first,) = await project.leave(await project.thread(), "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(first))
    await coordinator.mark(text="Four gates.", corrects=first)
    await coordinator.told(MarkOutOfDate(point=first, reason="Rebuilt."))
    await coordinator.family.finish(coordinator.root)
    assert (await project.entries())[-1].state == PointState.IN_USE


@pytest.mark.parametrize("stopped", [True, False])
async def test_what_a_coordinator_marked_that_did_not_finish_is_only_offered(
    project: Any, runs: Runs, stopped: bool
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


@pytest.mark.parametrize(
    "summaries", [SummarySizes(run=100, runs=100, conversation=150)], indirect=True
)
@pytest.mark.parametrize("by_person", [False, True])
async def test_what_a_run_that_folds_marks_is_only_offered(
    project: Any, projects: Projects, threads: Threads, by_person: bool
) -> None:
    if by_person:
        await projects.change(project.project_id, memory=Mode.MANUAL)
    for _ in range(2):
        coordinator, _ = await project.coordinate()
        await coordinator.family.finish(coordinator.root, "a" * 80)
    fold, told = await project.coordinate()
    run = (await threads.runs(project.console))[-1]
    assert (run.id, run.folds_to, told) == (fold.family.run_id, 1, "")
    assert "belongs in the memory of the project" in run.task
    # It sees what the project has, and it takes nothing in.
    await fold.told(SearchMemory(words="gates"))
    mark = await fold.mark(text="Three gates.")
    await fold.family.finish(fold.root)

    (offer,) = await project.entries()
    assert (offer.state, offer.for_person) == (PointState.OFFERED, by_person)
    assert (offer.made_from, offer.found_by) == (mark, fold.root)
    # No run is entered for it alone.
    assert len(await threads.runs(project.console)) == 3
    _, told = await project.coordinate()
    assert ("Three gates." in told) is not by_person


async def test_an_offer_names_the_entry_that_took_the_place_of_the_corrected_one(
    project: Any,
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
        f"It corrects entry {first}, which is not in use any more. Entry {newer.id}"
        " took its place." in told
    )
    offer = (await project.entries())[-1]
    said = await coordinator.told(_take(offer.id, replaces=newer.id))
    assert said.endswith(f"Point {newer.id} is out of date.")


async def test_an_entry_says_that_its_work_is_not_there(
    project: Any, console_requests: Console, projects: Projects, threads: Threads
) -> None:
    local = {"repository": "Gates", "moves_start": True}
    await projects.change(project.project_id, **local)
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


REMOTE = {"repository": "Gates", "remote": "https://git.example/team/gates"}


@pytest.mark.parametrize(
    ("fields", "taken", "missing"),
    [
        # Nobody knows what a person brings in at a remote.
        (REMOTE | {"moves_start": True}, True, None),
        ({"repository": None, "moves_start": True}, True, None),
        ({"repository": "Gates", "moves_start": False}, True, None),
        ({"repository": "Gates", "moves_start": True}, True, "not_in"),
        (REMOTE | {"moves_start": True}, False, "given_up"),
    ],
)
async def test_work_is_missing_only_where_the_project_brings_it_in(
    fields: dict[str, Any],
    taken: bool,
    missing: str | None,
    project: Any,
    api: AsyncClient,
    tables: str,
) -> None:
    thread_id = await project.thread()
    (offer,) = await project.leave(thread_id, "The gate opens with a card.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(offer))
    changed = ", ".join(f"{name} = %({name})s" for name in fields)
    with psycopg.connect(tables) as connection:
        connection.execute(
            f"UPDATE projects SET {changed} WHERE id = %(id)s",
            fields | {"id": project.project_id},
        )
        connection.execute(
            "UPDATE threads SET state = 'closed' WHERE id = %s", (thread_id,)
        )
        connection.execute(
            "INSERT INTO thread_results (thread_id, state, taken)"
            " VALUES (%s, 'requested', %s)",
            (thread_id, taken),
        )
    page = await api.get(f"/api/projects/{project.project_id}/points")
    (entry,) = page.json()["points"]
    assert entry["work_missing"] == missing


@pytest.mark.parametrize(
    ("now", "missing"),
    [(None, "not_in"), ("brought_in", None), ("not_asked", "given_up")],
)
async def test_an_entry_goes_by_the_result_that_holds_its_run(
    now: str | None, missing: str | None, project: Any, api: AsyncClient, tables: str
) -> None:
    """The result of the first run was taken. Then the thread was opened again."""
    thread_id = await project.thread()
    (first,) = await project.leave(thread_id, "The gate opens with a card.")
    (second,) = await project.leave(thread_id, "The gate closes by itself.")
    coordinator, _ = await project.coordinate()
    for offer in (first, second):
        await coordinator.told(_take(offer))
    results: list[tuple[Any, ...]] = [("brought_in", True, 1)]
    if now is not None:
        results.append((now, now == "brought_in", None))
    with psycopg.connect(tables) as connection:
        connection.execute(
            "UPDATE projects SET repository = 'gates', moves_start = true"
        )
        for state, taken, counts_to in results:
            connection.execute(
                "INSERT INTO thread_results (thread_id, state, taken, counts_to_place)"
                " VALUES (%s, %s, %s, %s)",
                (thread_id, state, taken, counts_to),
            )
    page = await api.get(f"/api/projects/{project.project_id}/points")
    found = {one["text"]: one["work_missing"] for one in page.json()["points"]}
    assert found == {
        "The gate opens with a card.": None,
        "The gate closes by itself.": missing,
    }


async def test_a_thread_that_left_many_entries_can_be_given_up(
    project: Any, console_requests: Console, threads: Threads
) -> None:
    thread_id = await project.thread()
    await project.leave(thread_id, "One.")
    async with project.database.transaction() as data:
        (first,) = await data.points.of_project(project.project_id)
        for number in range(40):
            point = NewPoint(
                level=PointLevel.PROJECT,
                project_id=project.project_id,
                kind=PointKind.FACT,
                text=f"Gate {number}. " + "a" * 500,
                found_by=first.found_by,
            )
            await data.points.add(point)
    coordinator, _ = await project.coordinate()
    short = (await threads.one(thread_id)).short
    call = AskConsole(
        agent_id=coordinator.root,
        turn=2,
        step=2,
        call_id="c",
        request=CloseThread(thread=short, take_result=False),
    )
    answer = await console_requests.ask(call)
    assert isinstance(answer, Done)
    assert (await threads.one(thread_id)).state == ThreadState.CLOSED
    assert len(answer.text) < 9_000
    said, *lines, last = answer.text.splitlines()
    assert "Mark those as out of date" in said
    assert lines[0] == INFORMATION
    shown = [line for line in lines if line.startswith("- ")]
    assert max(map(len, shown)) == 300
    assert last == (
        f"{40 - len(shown)} more are left out here. list_points lists them with the"
        ' level "project".'
    )


async def test_a_person_reads_the_points_of_a_project(
    project: Any, api: AsyncClient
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
    project: Any, projects: Projects, threads: Threads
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
