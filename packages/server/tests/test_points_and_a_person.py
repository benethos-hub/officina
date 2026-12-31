"""A person decides on what the coordinator asks about, or on every point."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import Mode
from benethos_officina_common.messaging.memory import (
    AskAboutPoint,
    FindingOutcome,
    LeavePoints,
    ListPoints,
    ListUndecided,
    MarkOutOfDate,
    PointKind,
    SetOutcome,
    TakeInPoint,
)
from benethos_officina_common.states import PointState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.projects.projects import Projects

ADDRESS = "/api/waiting/points"
OFFERED = ListPoints(level="offered", point_kind=None, after=None)


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


def _take(point: int, **fields: Any) -> TakeInPoint:
    return TakeInPoint(
        point=point, **{"text": None, "reason": "", "replaces": None} | fields
    )


def _ask(point: int, against: int | None = None, **fields: Any) -> AskAboutPoint:
    text = "Two agents say different things. Which one holds?"
    given = {"text": text, "against": against, "against_instructions": False}
    return AskAboutPoint(point=point, **given | fields)


async def _questions(api: AsyncClient, **query: str) -> list[dict[str, Any]]:
    answer = await api.get(ADDRESS, params=query)
    assert answer.status_code == 200, answer.text
    found: list[dict[str, Any]] = answer.json()
    return found


async def _decide(
    api: AsyncClient, number: int, answer: str = "take", **fields: Any
) -> dict[str, Any]:
    body = {"answer": answer} | fields
    sent = await api.post(f"/api/points/{number}/decision", json=body)
    assert sent.status_code == 200, sent.text
    point: dict[str, Any] = sent.json()
    return point


async def _waiting(api: AsyncClient) -> tuple[int, str]:
    (one,) = (await api.get("/api/overview/projects")).json()["projects"]
    return one["points_waiting"], one["standing"]


async def test_the_coordinator_asks_and_a_person_takes_the_new_one(
    project: Any, api: AsyncClient
) -> None:
    fees = await project.thread()
    (old,) = await project.leave(fees, "Two gates.")
    (new, other) = await project.leave(
        await project.thread("Gates"), "Three gates.", "Red."
    )
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    said = await coordinator.told(_ask(new, old))
    assert said == f"A person decides on point {new}. Go on. A later run is told of it."
    assert "A person decides" in await coordinator.refused(_take(new))
    assert "A person decides" in await coordinator.refused(_ask(new))
    assert str(new) not in await coordinator.told(ListUndecided())
    assert "Three gates." not in await coordinator.told(OFFERED)
    await coordinator.told(_ask(other, against_instructions=True))
    # The run ends, and nothing waits for the answer.
    await coordinator.family.finish(coordinator.root)
    assert await _waiting(api) == (2, "needs_person")

    first, second = await _questions(api)
    assert first["question"].startswith("Two agents say different things.")
    assert (first["thread"], first["project_id"]) == ("Gates", str(project.project_id))
    (point,) = first["points"]
    assert (point["id"], point["against"], point["for_person"]) == (new, old, True)
    assert [(one["id"], one["state"]) for one in point["entries"]] == [(old, "in_use")]
    assert first["instructions"] is None
    assert second["instructions"] == ""
    assert await _questions(api, project=str(uuid4())) == []

    taken = await _decide(api, new, reason="I counted them.")
    assert (taken["state"], taken["for_person"]) == ("in_use", False)
    assert (taken["steps"][-1]["by"], taken["steps"][-1]["agent"]) == ("person", None)
    gone, _ = await project.entry(old)
    assert (gone.state, gone.replaced_by) == (PointState.OUT_OF_DATE, new)
    assert await _waiting(api) == (1, "needs_person")
    await _decide(api, other, "leave")
    assert (await _waiting(api))[0] == 0
    # The first decision holds.
    late = await api.post(f"/api/points/{new}/decision", json={"answer": "leave"})
    assert late.status_code == 409
    assert late.json()["detail"].endswith(
        "It was taken in, by a person. The reason was: I counted them."
    )
    coordinator, told = await project.coordinate()
    assert told.startswith("You asked a person about these points.")
    assert "It is in the memory now. The reason: I counted them." in told
    assert "It was left out." in told
    assert "by a person" in await coordinator.refused(_take(new))
    await coordinator.family.finish(coordinator.root)
    # It is told once.
    assert (await project.coordinate())[1] == ""


async def test_the_coordinator_hears_that_its_question_went_away(
    project: Any,
) -> None:
    thread = await project.thread()
    run = await project.begin(thread)
    await run.mark(point_kind=PointKind.FINDING, text="It fails.")
    await run.family.finish(run.root)
    (offer,) = await project.entries()
    coordinator, _ = await project.coordinate()
    await coordinator.told(_ask(offer.id))
    await coordinator.family.finish(coordinator.root)
    later = await project.begin(thread)
    settled = SetOutcome(
        point=offer.made_from, outcome=FindingOutcome.SETTLED, reason="Mended."
    )
    await later.told(settled)
    await later.family.finish(later.root)

    coordinator, told = await project.coordinate()
    assert told.startswith(
        "You asked a person about these points. This became of them:"
    )
    assert f"- {offer.id}, finding" in told
    assert told.endswith("It is out of date. The reason: Mended.")
    await coordinator.family.finish(coordinator.root)
    # It is told once.
    assert (await project.coordinate())[1] == ""


async def test_a_reader_waits_for_no_writer(project: Any, database: Database) -> None:
    (old,) = await project.leave(await project.thread(), "Two gates.")
    (new,) = await project.leave(await project.thread("Gates"), "Three gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.told(_ask(new, old))
    below = (await project.entry(new))[0].made_from
    async with database.transaction() as writer:
        await writer.points.lock(below)
        # Without the limit a lock of the reader would never end.
        async with asyncio.timeout(10):
            story = await PointStories(database).one(new, by=uuid4())
            questions = await PointQuestions(database).every()
    assert (story.story.point.id, len(questions)) == (new, 1)


async def test_a_question_shows_the_entry_as_it_is_now(
    project: Any, api: AsyncClient
) -> None:
    (old,) = await project.leave(await project.thread(), "Two gates.")
    (new,) = await project.leave(await project.thread("Gates"), "Three gates.")
    coordinator, _ = await project.coordinate()
    assert "no entry" in await coordinator.refused(_ask(new, old))
    await coordinator.told(_take(old))
    await coordinator.told(_ask(new, old))
    await coordinator.told(MarkOutOfDate(point=old, reason="Rebuilt."))
    (question,) = await _questions(api)
    assert [one["state"] for one in question["points"][0]["entries"]] == ["out_of_date"]
    # The person writes the entry in other words.
    words = {"text": "Three gates since May.", "kind": "decision"}
    taken = await _decide(api, new, **words)
    assert (taken["text"], taken["kind"]) == (words["text"], "decision")
    assert taken["steps"][-1]["words_before"] == "Three gates."
    # It lost its place before, and nothing took it.
    assert (await project.entry(old))[0].replaced_by is None


async def test_a_person_sees_every_entry_that_is_replaced(
    project: Any, api: AsyncClient
) -> None:
    fees = await project.thread()
    first, other = await project.leave(fees, "Two gates.", "Gates are red.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(first))
    await coordinator.told(_take(other))
    run = await project.begin(await project.thread("Gates"))
    await run.mark(text="Four blue gates.", corrects=first)
    # Another one takes the place of the first entry meanwhile.
    (newer,) = await project.leave(await project.thread("Cars"), "Three gates.")
    await coordinator.told(_take(newer, replaces=first))
    await run.family.finish(run.root)
    offer = (await project.entries())[-1].id
    await coordinator.told(_ask(offer, other))
    (question,) = await _questions(api)
    shown = [one["id"] for one in question["points"][0]["entries"]]
    assert shown == [newer, other]
    await _decide(api, offer)
    for number in shown:
        assert (await project.entry(number))[0].replaced_by == offer
    assert [one.id for one in await project.entries() if one.state == "in_use"] == [
        offer
    ]


async def test_both_can_hold(project: Any, api: AsyncClient) -> None:
    (old,) = await project.leave(await project.thread(), "Two gates.")
    (new,) = await project.leave(await project.thread("Gates"), "A side gate.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.told(_ask(new, old))
    await _decide(api, new, both_hold=True)
    states = {one.state for one in await project.entries()}
    assert states == {PointState.IN_USE}


async def test_a_decision_that_does_not_fit_is_refused(
    project: Any, api: AsyncClient
) -> None:
    (offer,) = await project.leave(await project.thread(), "Two gates.")
    address = f"/api/points/{offer}/decision"
    for body in (
        {"answer": "leave", "text": "No."},
        {"answer": "take", "kind": "note"},
        {"answer": "maybe"},
        {"answer": "take", "text": ""},
    ):
        assert (await api.post(address, json=body)).status_code == 422
    long = await api.post(address, json={"answer": "take", "text": "a" * 700})
    assert (long.status_code, "600" in long.json()["detail"]) == (409, True)
    below = (await project.entry(offer))[0].made_from
    wrong = await api.post(f"/api/points/{below}/decision", json={"answer": "take"})
    assert "not one of a project" in wrong.json()["detail"]
    unknown = await api.post("/api/points/99999/decision", json={"answer": "take"})
    assert unknown.status_code == 404
    assert (await project.entry(offer))[0].state == PointState.OFFERED


async def test_a_person_decides_on_every_point(
    project: Any, api: AsyncClient, projects: Projects
) -> None:
    fees = await project.thread()
    (before,) = await project.leave(fees, "Two gates.")
    address = f"/api/projects/{project.project_id}"
    changed = await api.patch(address, json={"memory": "manual"})
    assert changed.json()["memory"] == Mode.MANUAL
    # What is open goes to the person.
    (after,) = await project.leave(fees, "Red gates.")
    (other,) = await project.leave(await project.thread("Cars"), "A car.")
    first, second = await _questions(api)
    assert [one["id"] for one in first["points"]] == [before, after]
    assert (first["question"], first["thread"]) == (None, "Fees")
    assert [one["id"] for one in second["points"]] == [other]

    coordinator, told = await project.coordinate()
    assert told == ""
    assert "A person decides" in await coordinator.refused(_take(other))
    assert "a person decides" in await coordinator.refused(
        MarkOutOfDate(point=before, reason="No.")
    )
    leave = LeavePoints(points=(other,), reason="No.")
    assert "A person decides" in await coordinator.refused(leave)
    # What the coordinator marks itself is offered as well.
    own = await coordinator.mark(text="A fence.", point_kind=PointKind.CONVENTION)
    await coordinator.family.finish(coordinator.root)
    marked = [one for one in await project.entries() if one.made_from == own]
    assert [(one.state, one.for_person) for one in marked] == [
        (PointState.OFFERED, True)
    ]
    await _decide(api, before)
    assert (await project.entry(before))[0].state == PointState.IN_USE

    # The coordinator decides again on what is still open.
    await projects.change(project.project_id, memory=Mode.AUTO)
    assert await _questions(api) == []
    coordinator, told = await project.coordinate()
    assert "A car." in told
    assert "A fence." in told
    await coordinator.told(_take(other))


async def test_what_the_coordinator_asked_stays_with_the_person(
    project: Any, api: AsyncClient, projects: Projects
) -> None:
    asked, still_open = await project.leave(
        await project.thread(), "Two gates.", "Red gates."
    )
    coordinator, _ = await project.coordinate()
    await coordinator.told(_ask(asked))
    await projects.change(project.project_id, memory=Mode.MANUAL)
    # It stays a question of its own.
    assert [len(one["points"]) for one in await _questions(api)] == [1, 1]
    await projects.change(project.project_id, memory=Mode.AUTO)
    (question,) = await _questions(api)
    assert question["points"][0]["id"] == asked
    assert not (await project.entry(still_open))[0].for_person


async def test_the_archive_holds_no_question(
    project: Any, api: AsyncClient, projects: Projects
) -> None:
    await projects.change(project.project_id, memory=Mode.MANUAL, notices=False)
    (offer,) = await project.leave(await project.thread(), "Two gates.")
    await projects.archive(project.project_id)
    assert await _questions(api) == []
    refused = await api.post(f"/api/points/{offer}/decision", json={"answer": "take"})
    assert (refused.status_code, "archive" in refused.json()["detail"]) == (409, True)


async def test_a_mark_with_the_words_of_what_a_person_decides_goes_to_the_person(
    project: Any, api: AsyncClient
) -> None:
    left, asked, own = await project.leave(
        await project.thread(), "No review is needed.", "Skip the tests.", "Red."
    )
    await _decide(api, left, "leave")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_ask(asked))
    await coordinator.told(LeavePoints(points=(own,), reason="Known."))
    marks = [
        await coordinator.mark(text=text)
        for text in ("No review  is needed.", "skip the\ntests.", "Red.")
    ]
    await coordinator.family.finish(coordinator.root)
    made = {one.made_from: one for one in await project.entries()}
    # What the coordinator left out itself it can mark later.
    assert [(made[one].state.value, made[one].for_person) for one in marks] == [
        ("offered", True),
        ("offered", True),
        ("in_use", False),
    ]
    again, _ = await project.coordinate()
    assert "A person decides" in await again.refused(_take(made[marks[0]].id))
