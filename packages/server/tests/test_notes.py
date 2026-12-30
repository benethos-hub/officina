"""The coordinator keeps notes for its later runs. Only it and a person read them."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import (
    ChangePoint,
    Evidence,
    ListPoints,
    PointKind,
    ReadPoint,
    SearchMemory,
    TakeBackPoint,
    WriteNote,
)
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import PointLevel
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.shared.memory import NewPoint

IN_THREAD = ListPoints(level="thread", point_kind=None, after=None)
GOALS = "Know how many cars there are.\nThe thread count-cars serves this."


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


@pytest.fixture
def url(project: Any) -> str:
    return f"/api/projects/{project.project_id}/notes"


def _change(note: int, **fields: Any) -> ChangePoint:
    return ChangePoint(
        point=note, **{"text": None, "reason": None, "evidence": None} | fields
    )


def _back(note: int, reason: str = "") -> TakeBackPoint:
    return TakeBackPoint(point=note, reason=reason)


async def _write(coordinator: Any, text: str) -> int:
    """Let a coordinator write a note and return its number."""
    said = await coordinator.told(WriteNote(text=text))
    number = int(said.split()[1])
    assert said == f"Note {number} is written."
    return number


async def _list(project: Any, *, go_on: bool = False) -> tuple[Any, str]:
    """Begin the next run of the console. Return it with its list of notes."""
    run, console = await project.brief(go_on=go_on)
    _, _, listed = console.overview.partition(
        "Your notes, the one changed last first:\n"
    )
    return run, listed


async def test_a_note_lives_through_runs_and_a_person_has_the_last_word(
    project: Any, api: AsyncClient
) -> None:
    first, listed = await _list(project)
    assert listed == "You keep no note yet."
    number = await _write(first, GOALS)
    await first.family.fail(first.root)

    second, listed = await _list(project, go_on=True)
    assert listed == f"- {number}: Know how many cars there are."
    whole = await second.told(ReadPoint(point=number))
    heading, *lines = whole.splitlines()
    assert heading.startswith(f"Note {number}, written by you on ")
    assert lines == [f"> {line}" for line in GOALS.splitlines()]
    changed = await second.told(_change(number, text="Know the cars and bicycles."))
    assert changed == f"Note {number} is changed."

    other = await project.begin(await project.thread())
    missing = number + 1_000
    for one in (number, missing):
        refused = await other.refused(ReadPoint(point=one))
        assert refused == f"There is no point {one} that you can read."
    await other.family.finish(other.root)
    await second.family.finish(second.root)

    gone = await api.post(f"/api/points/{number}/take-back", json={"reason": "Done."})
    assert (gone.status_code, gone.json()["state"]) == (200, "taken_back")
    third, listed = await _list(project)
    assert listed == "You keep no note yet."
    refused = await third.refused(ReadPoint(point=number))
    assert refused == f"There is no point {number} that you can read."
    back = await api.post(f"/api/points/{number}/undo", json={})
    assert back.json()["text"] == "Know the cars and bicycles."
    assert "written by you" in await third.told(ReadPoint(point=number))


async def test_the_list_begins_with_the_note_that_was_changed_last(
    project: Any, api: AsyncClient, url: str
) -> None:
    run, _ = await _list(project)
    goals = await _write(run, "\n  Goals:  all cars.\nMore.")
    plan = await _write(run, "b" * 200)
    assert await run.told(_change(goals, text="Goals: all cars.")) is not None
    of_person = (await api.post(url, json={"text": "Ask Ann."})).json()["id"]
    lines = [
        f"- {of_person}, note, of this console, changed last by a person: Ask Ann.",
        f"- {goals}, note, of this console: Goals: all cars.",
        f"- {plan}, note, of this console: {'b' * 94} [...]",
    ]
    # Nothing says that others wrote them.
    assert (await run.told(IN_THREAD)).splitlines() == lines
    only = ListPoints(level="thread", point_kind=PointKind.NOTE, after=None)
    assert (await run.told(only)).splitlines() == lines
    facts = ListPoints(level="thread", point_kind=PointKind.FACT, after=None)
    assert await run.told(facts) == "There is no point."
    await run.family.finish(run.root)
    _, listed = await _list(project)
    assert listed.splitlines() == [
        f"- {of_person}, changed last by a person: Ask Ann.",
        f"- {goals}: Goals: all cars.",
        f"- {plan}: {'b' * 94} [...]",
    ]


async def test_the_overview_has_room_for_every_note(
    project: Any, api: AsyncClient, url: str
) -> None:
    for number in range(30):
        await api.post(url, json={"text": "a" * 200})
        await project.thread(f"{number} " + "t" * 190)
    _, console = await project.brief()
    assert console.overview.count("a [...]") == 30
    assert "more are left out." in console.overview


async def test_a_note_does_not_count_as_a_point_of_the_turn(project: Any) -> None:
    run, _ = await _list(project)
    for number in range(5):
        await _write(run, f"{number}")
    # The limit in these tests is three points.
    for _ in range(3):
        await run.mark()
    assert "3 points in this turn" in await run.refused(run.point())
    await _write(run, "One more.")


async def test_a_note_is_no_point_for_others(project: Any) -> None:
    run, _ = await _list(project)
    note = await _write(run, "Ask Ann.")
    kind = await run.refused(run.point(point_kind=PointKind.NOTE))
    assert kind.startswith("This kind is not in use. Take one of: decision,")
    corrects = await run.refused(run.point(corrects=note))
    assert corrects == f"You read no point {note} above you, so you cannot correct it."
    fields: dict[str, Any]
    for fields in ({"reason": "So."}, {"evidence": (Evidence(sort="run", text="3"),)}):
        said = await run.refused(_change(note, text="Ask Ben.", **fields))
        assert said == "A note has words alone, so only its text can change."
    assert await run.refused(_change(note)) == f"Nothing would change in note {note}."


# One test for each way in which another agent could get at a note.


@pytest.fixture
async def note(project: Any) -> int:
    run = await project.begin(project.console)
    number = await _write(run, "The fee of parking is a secret plan.")
    await run.family.finish(run.root)
    return number


@pytest.fixture
async def others(
    project: Any, projects: Projects, threads: Threads, note: int
) -> list[tuple[Any, UUID]]:
    """Agents that may not get at the note, each with its run.

    They are the first agent of a thread, one that it spawned, and the coordinator of
    another project. A coordinator spawns nobody.
    """
    run = await project.begin(await project.thread())
    other = await projects.enter("bicycles")
    (console,) = await threads.of_project(other.id)
    beside = await project.begin(console.id)
    return [(run, run.root), (run, await run.spawn("all")), (beside, beside.root)]


async def test_no_other_agent_gets_a_note_by_its_number(
    note: int, others: list[tuple[Any, UUID]]
) -> None:
    missing = note + 1_000
    for run, agent in others:
        for request in (
            ReadPoint(point=note),
            _change(note, text="Mine."),
            _back(note),
            run.point(corrects=note),
        ):
            name = "corrects" if request.kind == "mark_point" else "point"
            other = request.model_copy(update={name: missing})
            said = await run.refused(request, agent)
            same = await run.refused(other, agent)
            assert said == same.replace(str(missing), str(note))


async def test_no_other_agent_finds_a_note_with_a_search(
    others: list[tuple[Any, UUID]],
) -> None:
    for run, agent in others:
        found = await run.told(SearchMemory(words="fee parking"), agent)
        assert found.startswith("No point above you holds")


async def test_no_other_agent_finds_a_note_in_a_list(
    others: list[tuple[Any, UUID]],
) -> None:
    levels: tuple[Any, ...] = ("own", "tree", "thread", "project", "offered")
    for run, agent in others:
        for level in levels:
            asked = ListPoints(level=level, point_kind=None, after=None)
            assert "secret plan" not in str(await run.ask(asked, agent))


async def test_no_other_agent_gets_a_note_with_its_task(
    others: list[tuple[Any, UUID]],
) -> None:
    for run, agent in others:
        briefing = await run.family.begin(agent)
        assert isinstance(briefing, Briefing)
        assert "secret plan" not in briefing.model_dump_json()


async def test_only_a_coordinator_writes_a_note(
    others: list[tuple[Any, UUID]],
) -> None:
    for run, agent in others[:2]:
        assert await run.refused(WriteNote(text="Mine."), agent) == (
            "Only the coordinator in the console of a project keeps notes."
        )


async def test_a_note_goes_no_further(project: Any, api: AsyncClient) -> None:
    """It is not offered, and no list of points for a person has it."""
    run = await project.begin(project.console)
    number = await _write(run, "Ask Ann.")
    await run.family.finish(run.root)
    assert await project.entries() == []
    of_console = await api.get(f"/api/threads/{project.console}/points")
    assert of_console.json() == []
    (listed,) = (await api.get(f"/api/projects/{project.project_id}/notes")).json()
    assert (listed["id"], listed["level"], listed["kind"]) == (number, "thread", "note")
    assert (listed["thread_id"], listed["project_id"]) == (
        str(project.console),
        str(project.project_id),
    )
    assert listed["found_by"]["type"] == "coordinator"


async def test_the_notes_have_limits(project: Any, api: AsyncClient, url: str) -> None:
    run, _ = await _list(project)
    longs = [await _write(run, f"{number}" * 8_000) for number in range(7)]
    full = "All notes together have at most 60000 characters. Shorten another one or"
    for text in (
        await run.refused(WriteNote(text="a" * 4_001)),
        await _refused(api, "POST", url, text="a" * 4_001),
    ):
        assert text == f"{full} take it back."
    # One that is worded anew counts once.
    await run.told(_change(longs[0], text="a" * 8_000))
    await run.told(_back(longs[1]))
    more = await _write(run, "b" * 8_000)
    # The words that come back need room as well.
    await _write(run, "c" * 3_000)
    undo = f"/api/points/{longs[1]}/undo"
    assert (await _refused(api, "POST", undo)).startswith(full)
    await run.told(_change(more, text="b"))
    assert (await api.post(undo, json={})).status_code == 200


async def test_a_project_has_thirty_notes(
    project: Any, api: AsyncClient, url: str
) -> None:
    run, _ = await _list(project)
    first = await _write(run, "a")
    for _ in range(29):
        assert (await api.post(url, json={"text": "a"})).status_code == 201
    limit = "There are 30 notes, which is the limit. Take back one that is needed no"
    assert await run.refused(WriteNote(text="a")) == f"{limit} more."
    assert await _refused(api, "POST", url, text="a") == f"{limit} more."
    await run.told(_back(first))
    await _write(run, "a")
    undo = f"/api/points/{first}/undo"
    assert await _refused(api, "POST", undo) == f"{limit} more."
    whole = (await api.get(f"/api/points/{first}")).json()
    assert whole["state"] == "taken_back"


async def _refused(api: AsyncClient, method: str, path: str, **body: Any) -> str:
    answer = await api.request(method, path, json=body)
    assert answer.status_code == 409, answer.text
    return str(answer.json()["detail"])


async def test_no_note_holds_a_secret(project: Any, api: AsyncClient, url: str) -> None:
    run, _ = await _list(project)
    number = await _write(run, "Ask Ann.")
    secret = "the password is " + "Tr0ub4dor" + "x9"
    for said in (
        await run.refused(WriteNote(text=secret)),
        await run.refused(_change(number, text=secret)),
        await run.refused(_back(number, secret)),
        await _refused(api, "POST", url, text=secret),
        await _refused(api, "PATCH", f"/api/points/{number}", text=secret),
        await _refused(api, "PATCH", f"/api/points/{number}", text="a", why=secret),
        await _refused(api, "POST", f"/api/points/{number}/take-back", reason=secret),
    ):
        assert said.startswith("The text seems to hold")
        assert "Tr0ub4dor" not in said


# What a person does.


async def test_a_person_changes_a_note_and_an_undo_takes_each_step_back(
    project: Any, api: AsyncClient, url: str
) -> None:
    run, _ = await _list(project)
    number = await _write(run, "Ask Ann.")
    await run.told(_change(number, text="Ask Ben."))
    path = f"/api/points/{number}"
    # What the coordinator did can be taken back too.
    assert (await api.post(f"{path}/undo", json={})).json()["text"] == "Ask Ann."
    mine = await api.patch(path, json={"text": "Ask Eve.", "why": "Ann is away."})
    assert (mine.status_code, mine.json()["text"]) == (200, "Ask Eve.")
    whole = await run.told(ReadPoint(point=number))
    assert "written by you" in whole
    assert "changed last by a person" in whole
    # The coordinator changes what a person wrote.
    await run.told(_change(number, text="Ask Eve soon."))
    steps = (await api.get(path)).json()["steps"]
    assert [(one["what"], one["by"], one["words_before"]) for one in steps] == [
        ("written", "coordinator", None),
        ("reworded", "coordinator", "Ask Ann."),
        ("undone", "person", "Ask Ben."),
        ("reworded", "person", "Ask Ann."),
        ("reworded", "coordinator", "Ask Eve."),
    ]
    assert steps[3]["reason"] == "Ann is away."
    assert steps[4]["run_id"] == steps[0]["run_id"] is not None


async def test_an_undo_of_a_new_note_takes_it_back(
    project: Any, api: AsyncClient, url: str
) -> None:
    written = await api.post(url, json={"text": "Ask Ann."})
    note = written.json()
    assert (written.status_code, note["found_by"]) == (201, None)
    assert [one["by"] for one in note["steps"]] == ["person"]
    path = f"/api/points/{note['id']}"
    assert (await api.post(f"{path}/undo", json={})).json()["state"] == "taken_back"
    assert (await api.get(url)).json() == []
    again = await _refused(api, "POST", f"{path}/undo")
    assert again == "The newest decision was taken back already."
    for method, where in (("POST", f"{path}/take-back"), ("PATCH", path)):
        said = await _refused(api, method, where)
        assert said == f"Point {note['id']} is not in use."


async def test_a_note_is_no_entry_and_an_entry_is_no_note(
    project: Any, api: AsyncClient, url: str
) -> None:
    note = (await api.post(url, json={"text": "Ask Ann."})).json()["id"]
    path = f"/api/points/{note}"
    for field in ({"pinned": True}, {"kind": "fact"}, {"reason": "So."}):
        said = await _refused(api, "PATCH", path, **field)
        assert said == "Only the words of a note can change."
    for what in ("block", "use-again"):
        said = await _refused(api, "POST", f"{path}/{what}")
        assert said == f"Point {note} is not one of a project."
    points = f"/api/projects/{project.project_id}/points"
    entry = (await api.post(points, json={"kind": "fact", "text": "a"})).json()["id"]
    said = await _refused(api, "POST", f"/api/points/{entry}/take-back")
    assert said == f"Point {entry} is no note."
    thread = await project.thread()
    async with project.database.transaction() as data:
        of_thread = await data.points.add(
            NewPoint(
                level=PointLevel.THREAD,
                project_id=project.project_id,
                thread_id=thread,
                kind=PointKind.FACT,
                text="a",
            )
        )
    said = await _refused(api, "POST", f"/api/points/{of_thread}/take-back")
    assert said == f"Point {of_thread} is not one of a project."


async def test_a_project_in_the_archive_keeps_its_notes_as_they_are(
    project: Any, projects: Projects, api: AsyncClient, url: str
) -> None:
    note = (await api.post(url, json={"text": "Ask Ann."})).json()
    await projects.archive(project.project_id)
    path = f"/api/points/{note['id']}"
    for method, where, body in (
        ("POST", url, {"text": "a"}),
        ("PATCH", path, {"text": "a"}),
        ("POST", f"{path}/take-back", {}),
        ("POST", f"{path}/undo", {}),
    ):
        said = await _refused(api, method, where, **body)
        assert said == "The project is in the archive."
    assert (await api.get(url)).json() == [note]


async def test_what_does_not_fit_is_refused(api: AsyncClient, url: str) -> None:
    for text in ("", "a" * 8_001):
        assert (await api.post(url, json={"text": text})).status_code == 422
    named = await api.post(url, json={"text": "a", "name": "goals"})
    assert named.status_code == 422
    unknown = f"/api/projects/{uuid4()}/notes"
    assert (await api.get(unknown)).status_code == 404
    assert (await api.post(unknown, json={"text": "a"})).status_code == 404
    gone = await api.post("/api/points/99999/take-back", json={})
    assert gone.status_code == 404
    other = {"Origin": "https://other.example"}
    for where in (url, "/api/points/1/take-back"):
        answer = await api.post(where, json={"text": "a"}, headers=other)
        assert answer.status_code == 403


async def test_who_looks_at_the_memory_hears_of_a_note(
    project: Any, api: AsyncClient, url: str, live: Live
) -> None:
    run, _ = await _list(project)
    with live.changes() as changes:
        number = await _write(run, "Ask Ann.")
        path = f"/api/points/{number}"
        heard = [await changes.next()]
        await run.told(_change(number, text="Ask Ben."))
        heard.append(await changes.next())
        await api.patch(path, json={"text": "Ask Eve."})
        heard.append(await changes.next())
        await api.post(f"{path}/take-back", json={})
        heard.append(await changes.next())
        await api.post(url, json={"text": "a"})
        heard.append(await changes.next())
    assert {(one.what, one.project_id) for one in heard} == {
        ("memory", project.project_id)
    }
