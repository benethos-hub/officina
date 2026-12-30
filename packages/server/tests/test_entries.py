"""A person writes, changes, pins and blocks entries, and takes decisions back."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import (
    LeavePoints,
    MarkOutOfDate,
    PointKind,
    TakeInPoint,
)
from benethos_officina_common.states import PointState
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


class Person:
    """Asks the API as the page does."""

    def __init__(self, api: AsyncClient, project_id: object) -> None:
        self._api = api
        self._project = f"/api/projects/{project_id}"

    async def write(self, text: str, **fields: Any) -> dict[str, Any]:
        body = {"kind": "fact", "text": text} | fields
        return await self._done("POST", f"{self._project}/points", body, 201)

    async def change(self, number: int, **fields: Any) -> dict[str, Any]:
        return await self._done("PATCH", f"/api/points/{number}", fields)

    async def do(self, number: int, what: str, **fields: Any) -> dict[str, Any]:
        return await self._done("POST", f"/api/points/{number}/{what}", fields)

    async def read(self, number: int) -> dict[str, Any]:
        return await self._done("GET", f"/api/points/{number}", None)

    async def memory(self) -> dict[str, Any]:
        return await self._done("GET", f"{self._project}/points", None)

    async def refused(self, method: str, path: str, **body: Any) -> str:
        answer = await self._api.request(method, path, json=body)
        assert answer.status_code == 409, answer.text
        return str(answer.json()["detail"])

    async def _done(
        self, method: str, path: str, body: Any, status: int = 200
    ) -> dict[str, Any]:
        answer = await self._api.request(method, path, json=body)
        assert answer.status_code == status, answer.text
        found: dict[str, Any] = answer.json()
        return found


@pytest.fixture
def person(api: AsyncClient, project: Any) -> Person:
    return Person(api, project.project_id)


def _take(point: int, **fields: Any) -> TakeInPoint:
    return TakeInPoint(
        point=point, **{"text": None, "reason": "", "replaces": None} | fields
    )


async def test_a_person_writes_and_changes_an_entry(person: Person) -> None:
    evidence = [{"sort": "file", "text": "gates.md"}]
    entry = await person.write("Two gates.", reason="Cars.", evidence=evidence)
    number = entry["id"]
    assert (entry["state"], entry["found_by"], entry["evidence"]) == (
        "in_use",
        None,
        evidence,
    )
    assert [(one["what"], one["by"]) for one in entry["steps"]] == [
        ("written", "person")
    ]
    changed = await person.change(number, text="Three gates.", why="Counted.")
    assert (changed["text"], changed["reason"]) == ("Three gates.", "Cars.")
    step = changed["steps"][-1]
    assert (step["what"], step["reason"], step["words_before"]) == (
        "reworded",
        "Counted.",
        "Two gates.",
    )
    assert (await person.change(number, kind="finding"))["outcome"] == "open"
    # Nothing is kept of a change that changes nothing.
    same = await person.change(number, text="Three gates.")
    assert len(same["steps"]) == 3
    newer = await person.write("Four gates.", replaces=[number])
    old = await person.read(number)
    assert (old["state"], old["replaced_by"]) == ("out_of_date", newer["id"])
    assert "not in use" in await person.refused(
        "PATCH", f"/api/points/{number}", text="Five."
    )


async def test_what_does_not_fit_is_refused(
    person: Person, api: AsyncClient, project: Any, projects: Projects
) -> None:
    path = f"/api/projects/{project.project_id}/points"
    long = {"kind": "fact", "text": "a" * 700}
    assert "600" in await person.refused("POST", path, **long)
    note = await api.post(path, json={"kind": "note", "text": "A."})
    assert note.status_code == 422
    unknown = {"kind": "fact", "text": "A.", "replaces": [99999]}
    assert (await api.post(path, json=unknown)).status_code == 404
    nowhere = f"/api/projects/{uuid4()}/points"
    assert (
        await api.post(nowhere, json={"kind": "fact", "text": "A."})
    ).status_code == 404
    entry = await person.write("Here.")
    other = await projects.enter("other")
    elsewhere = f"/api/projects/{other.id}/points"
    body = {"kind": "fact", "text": "There.", "replaces": [entry["id"]]}
    assert "another project" in await person.refused("POST", elsewhere, **body)
    assert len((await person.memory())["points"]) == 1


async def test_an_outcome_goes_with_the_kind_of_a_point(
    person: Person, project: Any
) -> None:
    run = await project.begin(await project.thread())
    kinds = [PointKind.FINDING, PointKind.FINDING, PointKind.FACT]
    for place, one in enumerate(kinds):
        await run.mark(point_kind=one, text=f"Gate {place}.")
    await run.family.finish(run.root)
    offers = sorted(one.id for one in await project.entries())

    async def taken(number: int, **fields: Any) -> tuple[str, str | None]:
        entry = await person.do(number, "decision", answer="take", **fields)
        return entry["kind"], entry["outcome"]

    first, second, third = offers
    assert await taken(first, kind="fact") == ("fact", None)
    # The kind stays, and so does the outcome.
    assert await taken(second, kind="finding") == ("finding", "open")
    assert await taken(third, kind="finding") == ("finding", "open")
    undone = await person.do(first, "undo")
    assert (undone["kind"], undone["outcome"]) == ("finding", "open")


async def test_the_pinned_entries_share_a_limit(
    person: Person, api: AsyncClient, project: Any
) -> None:
    entry = await person.write("Two gates.", pinned=True)
    count = entry["characters"]
    assert (entry["pinned"], (await person.memory())["pinned_characters"]) == (
        True,
        count,
    )
    address = f"/api/projects/{project.project_id}"
    refused = await person.refused("PATCH", address, pinned_size=count - 1)
    assert refused.startswith(f"The pinned entries have {count} characters.")
    changed = await api.patch(address, json={"pinned_size": count + 10})
    assert changed.json()["pinned_size"] == count + 10

    other = await person.write("A fence.")
    point = f"/api/points/{other['id']}"
    assert "may have" in await person.refused("PATCH", point, pinned=True)
    long = f"/api/points/{entry['id']}"
    assert "may have" in await person.refused("PATCH", long, text="a" * 60)
    body = {"kind": "fact", "text": "More.", "pinned": True}
    assert "may have" in await person.refused("POST", f"{address}/points", **body)
    off = await person.change(entry["id"], pinned=False)
    assert (off["pinned"], off["steps"][-1]["what"]) == (False, "unpinned")
    on = await person.change(other["id"], pinned=True)
    assert (on["pinned"], on["steps"][-1]["what"]) == (True, "pinned")


async def test_a_pin_goes_to_the_one_that_takes_the_place(
    person: Person, api: AsyncClient, project: Any
) -> None:
    old = await person.write("Two gates.", pinned=True)
    short, long = await project.leave(
        await project.thread(), "Three gates.", "Four gates. " * 40
    )
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(short, replaces=old["id"]))
    assert not (await person.read(old["id"]))["pinned"]
    entry = await person.read(short)
    assert entry["pinned"]
    # The next one is too long. It takes the place without the pin.
    size = {"pinned_size": entry["characters"]}
    changed = await api.patch(f"/api/projects/{project.project_id}", json=size)
    assert changed.status_code == 200
    await coordinator.told(_take(long, replaces=short))
    assert not (await person.read(long))["pinned"]
    assert (await person.memory())["pinned_characters"] == 0
    # An undo brings the pin back, since it fits.
    undone = await person.do(short, "undo")
    assert (undone["state"], undone["pinned"]) == ("in_use", True)
    waits = await person.read(long)
    assert (waits["state"], waits["for_person"]) == ("offered", True)


async def test_an_undo_takes_a_whole_decision_back(
    person: Person, project: Any
) -> None:
    thread = await project.thread()
    (old,) = await project.leave(thread, "Two gates.")
    (new,) = await project.leave(await project.thread("Gates"), "Three gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.told(_take(new, text="3 gates.", replaces=old))
    assert await project.states(thread) == {PointState.OUT_OF_DATE}

    # It can be asked of either of the two.
    before = await person.do(old, "undo", reason="They were counted twice.")
    assert (before["state"], before["replaced_by"]) == ("in_use", None)
    assert before["steps"][-1]["what"] == "undone"
    assert await project.states(thread) == {PointState.IN_USE}
    offer = await person.read(new)
    assert (offer["state"], offer["text"]) == ("offered", "Three gates.")
    assert offer["for_person"]
    assert "A person decides" in await coordinator.refused(_take(new))
    again = await person.refused("POST", f"/api/points/{new}/undo")
    assert again == "The newest decision was taken back already."
    await person.do(new, "decision", answer="leave")
    back = await person.do(new, "undo")
    assert back["state"] == "offered"


async def test_a_later_decision_has_to_go_first(person: Person, project: Any) -> None:
    (old,) = await project.leave(await project.thread(), "Two gates.")
    (new,) = await project.leave(await project.thread("Gates"), "Three gates.")
    assert "Nobody decided" in await person.refused("POST", f"/api/points/{new}/undo")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.told(_take(new, replaces=old))
    await person.change(new, text="3 gates.")
    refused = await person.refused("POST", f"/api/points/{old}/undo")
    assert refused.startswith(f"Point {new} was changed with it and once more since.")
    assert (await person.do(new, "undo"))["text"] == "Three gates."
    assert (await person.read(old))["state"] == "out_of_date"


async def test_a_written_entry_is_left_out_when_it_is_taken_back(
    person: Person,
) -> None:
    old = await person.write("Two gates.", pinned=True)
    new = await person.write("Three gates.", replaces=[old["id"]])
    assert new["pinned"]
    undone = await person.do(new["id"], "undo")
    assert (undone["state"], undone["pinned"]) == ("left_out", False)
    before = await person.read(old["id"])
    assert (before["state"], before["pinned"]) == ("in_use", True)


async def test_a_blocked_entry_reaches_nobody_and_can_come_back(
    person: Person, project: Any
) -> None:
    thread = await project.thread()
    (entry, left) = await project.leave(thread, "Two gates.", "Red.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(entry))
    await coordinator.told(LeavePoints(points=(left,), reason="No."))
    blocked = await person.do(entry, "block", reason="It is wrong.")
    assert blocked["state"] == "blocked"
    states = [one.state for one in await project.of_thread(thread)]
    assert states == [PointState.BLOCKED, PointState.IN_USE]
    path = f"/api/points/{entry}/block"
    assert "blocked already" in await person.refused("POST", path)
    # The same words are blocked by the server, and a person can take that back.
    (again, other) = await project.leave(
        await project.thread("Gates"), "Two gates.", "A fence."
    )
    assert (await person.read(again))["state"] == "blocked"
    assert (await person.do(again, "undo"))["state"] == "offered"
    assert (await person.read(other))["state"] == "offered"
    await person.do(entry, "undo")
    assert await project.states(thread) == {PointState.IN_USE}


@pytest.mark.parametrize("both_hold", [True, False])
async def test_an_entry_is_used_again(
    person: Person, project: Any, both_hold: bool
) -> None:
    thread, beside = await project.thread(), await project.thread("Gates")
    (old,) = await project.leave(thread, "Two gates.")
    (new,) = await project.leave(beside, "Three gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await person.change(old, pinned=True)
    await coordinator.told(_take(new, replaces=old))
    await person.change(new, reason="Counted.")
    back = await person.do(old, "use-again", both_hold=both_hold)
    assert (back["state"], back["replaced_by"]) == ("in_use", None)
    # The pin goes back with the place.
    other = await person.read(new)
    assert (back["pinned"], other["pinned"]) == (not both_hold, both_hold)
    assert other["state"] == ("in_use" if both_hold else "out_of_date")
    assert await project.states(thread) == {PointState.IN_USE}
    kept = PointState.IN_USE if both_hold else PointState.OUT_OF_DATE
    assert await project.states(beside) == {kept}
    # That is one decision as well.
    undone = await person.do(old, "undo")
    assert (undone["state"], undone["replaced_by"]) == ("out_of_date", new)
    assert (await person.read(new))["pinned"]


async def test_a_point_names_what_goes_when_it_is_put_to_use(
    person: Person, project: Any
) -> None:
    thread = await project.thread()
    old, beside = await project.leave(thread, "Two gates.", "Cars.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await coordinator.told(_take(beside))
    run = await project.begin(thread)
    await run.mark(text="Three gates.", corrects=old)
    await run.family.finish(run.root)
    new = max(one.id for one in await project.entries())

    async def goes(number: int) -> list[int]:
        return [one["id"] for one in (await person.read(number))["entries"]]

    assert await goes(new) == [old]
    assert await goes(old) == await goes(beside) == []
    await coordinator.told(_take(new))
    assert (await person.read(new))["took_place_of"] == [old]
    assert (await goes(new), await goes(old)) == ([], [new])
    of_agent = (await person.read(new))["originals"][-1]
    assert (await goes(of_agent["id"]), of_agent["took_place_of"]) == ([], [])


@pytest.mark.parametrize("both_hold", [True, False])
async def test_a_single_point_that_was_left_out_is_put_to_use(
    person: Person, project: Any, both_hold: bool
) -> None:
    thread = await project.thread()
    (old,) = await project.leave(thread, "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(old))
    await person.change(old, pinned=True)
    run = await project.begin(thread)
    await run.mark(text="Three gates.", corrects=old)
    await run.mark(text="A crow.")
    await run.family.finish(run.root)
    first, second = sorted(one.id for one in await project.entries())[1:]
    await coordinator.told(LeavePoints(points=(first, second), reason="Dull."))
    used = await person.do(first, "use-again", both_hold=both_hold)
    assert (used["state"], used["pinned"]) == ("in_use", not both_hold)
    assert used["took_place_of"] == ([] if both_hold else [old])
    # The other one that was left out with it stays so.
    assert (await person.read(second))["state"] == "left_out"
    undone = await person.do(first, "undo")
    assert undone["state"] == "left_out"
    assert (await person.read(old))["pinned"]


async def test_an_entry_without_a_successor_is_used_again(
    person: Person, project: Any
) -> None:
    (entry,) = await project.leave(await project.thread(), "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(entry))
    path = f"/api/points/{entry}/use-again"
    assert "not out of date" in await person.refused("POST", path)
    await coordinator.told(MarkOutOfDate(point=entry, reason="Rebuilt."))
    assert (await person.do(entry, "use-again"))["state"] == "in_use"
