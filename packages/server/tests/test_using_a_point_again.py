"""A person uses a point again whose thread put another one in its place."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import (
    FindingOutcome,
    LeavePoints,
    MarkOutOfDate,
    PointKind,
    SetOutcome,
    TakeInPoint,
)
from benethos_officina_server.domain.catalog import Catalog

TWO, THREE, FOUR = "Two gates.", "Three gates.", "Four gates."


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


class Gates:
    """A thread whose runs correct the same point one after the other."""

    def __init__(self, project: Any, api: AsyncClient, thread_id: UUID) -> None:
        self.project = project
        self._api = api
        self._thread_id = thread_id

    async def correct(self, text: str) -> int:
        """Let a run correct the newest point of the thread. Return its offer."""
        newest = (await self.project.of_thread(self._thread_id))[-1]
        run = await self.project.begin(self._thread_id)
        await run.mark(text=text, corrects=newest.id)
        await run.family.finish(run.root)
        return int((await self.project.entries())[-1].id)

    async def in_thread(self) -> dict[str, str]:
        points = await self.project.of_thread(self._thread_id)
        return {one.text: one.state.value for one in points}

    async def in_project(self) -> dict[str, str]:
        entries = await self.project.entries()
        return {one.text: one.state.value for one in entries}

    async def goes(self, number: int) -> dict[str, str]:
        """Return what the page says before the click."""
        whole = (await self._api.get(f"/api/points/{number}")).json()
        return {one["text"]: one["state"] for one in whole["entries"]}

    async def do(self, number: int, what: str, **body: Any) -> None:
        answer = await self._api.post(f"/api/points/{number}/{what}", json=body)
        assert answer.status_code == 200, answer.text

    async def coordinate(self, *, takes: int = 0, leaves: int = 0) -> None:
        coordinator, _ = await self.project.coordinate()
        if takes:
            took = TakeInPoint(point=takes, text=None, reason="So.", replaces=None)
            await coordinator.told(took)
        if leaves:
            await coordinator.told(LeavePoints(points=(leaves,), reason="No."))
        await coordinator.family.finish(coordinator.root)


@pytest.fixture
async def gates(project: Any, api: AsyncClient) -> Gates:
    return Gates(project, api, await project.thread())


async def _first(gates: Gates) -> int:
    (number,) = await gates.project.leave(gates._thread_id, TWO)
    return int(number)


@pytest.mark.parametrize("both_hold", [False, True])
@pytest.mark.parametrize("decided", [False, True])
@pytest.mark.parametrize("left_out", [False, True])
async def test_what_the_thread_put_in_its_place_goes_unless_both_hold(
    gates: Gates, api: AsyncClient, *, left_out: bool, decided: bool, both_hold: bool
) -> None:
    old = await _first(gates)
    if left_out:
        await gates.coordinate(leaves=old)
    newer = await gates.correct(THREE)
    if decided:
        await gates.coordinate(takes=newer)
    state = "in_use" if decided else "offered"
    before = await gates.in_project(), await gates.in_thread()
    assert before[0] == {TWO: "left_out" if left_out else "out_of_date", THREE: state}
    assert before[1] == {TWO: "out_of_date", THREE: "in_use"}

    assert await gates.goes(old) == {THREE: state}
    await gates.do(old, "use-again", both_hold=both_hold)
    goes = {} if both_hold else {THREE: "out_of_date"}
    assert await gates.in_project() == {TWO: "in_use", THREE: state} | goes
    assert await gates.in_thread() == {TWO: "in_use", THREE: "in_use"} | goes

    await gates.do(old, "undo")
    assert (await gates.in_project(), await gates.in_thread()) == before
    waiting = (await api.get("/api/waiting/points")).json()
    asked = [point["id"] for one in waiting for point in one["points"]]
    assert asked == ([] if decided or both_hold else [newer])


async def _used_again(gates: Gates) -> tuple[int, int]:
    """Take a finding in, mark it out of date and use it again.

    Return the number of the entry and that of the point of the thread.
    """
    run = await gates.project.begin(gates._thread_id)
    await run.mark(point_kind=PointKind.FINDING, text=TWO)
    await run.family.finish(run.root)
    (entry,) = await gates.project.entries()
    await gates.coordinate(takes=entry.id)
    coordinator, _ = await gates.project.coordinate()
    await coordinator.told(MarkOutOfDate(point=entry.id, reason="Rebuilt."))
    await coordinator.family.finish(coordinator.root)
    await gates.do(entry.id, "use-again")
    return entry.id, entry.made_from


async def test_an_undo_goes_past_the_outcome_that_the_thread_set_since(
    gates: Gates,
) -> None:
    entry, below = await _used_again(gates)
    run = await gates.project.begin(gates._thread_id)
    settled = SetOutcome(point=below, outcome=FindingOutcome.SETTLED, reason="Mended.")
    await run.told(settled)
    await run.family.finish(run.root)
    await gates.do(entry, "undo")
    assert await gates.in_project() == {TWO: "out_of_date"}
    (point,) = await gates.project.of_thread(gates._thread_id)
    assert (point.state, point.outcome) == ("out_of_date", FindingOutcome.SETTLED)


async def test_an_undo_says_what_the_thread_changed_since(
    gates: Gates, api: AsyncClient
) -> None:
    entry, below = await _used_again(gates)
    await gates.correct(THREE)
    refused = await api.post(f"/api/points/{entry}/undo", json={})
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        f"Its thread changed point {below} since, so this cannot be taken back. Block"
        " the entry or write another one in its place."
    )


async def test_the_newest_of_several_goes_and_one_that_was_left_out_leaves_the_thread(
    gates: Gates,
) -> None:
    old = await _first(gates)
    await gates.correct(THREE)
    newest = await gates.correct(FOUR)
    assert await gates.goes(old) == {FOUR: "offered"}
    await gates.coordinate(leaves=newest)
    assert await gates.goes(old) == {}
    await gates.do(old, "use-again")
    assert await gates.in_project() == {
        TWO: "in_use",
        THREE: "out_of_date",
        FOUR: "left_out",
    }
    assert await gates.in_thread() == {
        TWO: "in_use",
        THREE: "out_of_date",
        FOUR: "out_of_date",
    }


async def test_an_offer_that_came_back_takes_the_place_too(
    gates: Gates, api: AsyncClient
) -> None:
    old = await _first(gates)
    await gates.do(old, "decision", answer="leave")
    await gates.correct(THREE)
    await gates.do(old, "undo")
    (question,) = (await api.get("/api/waiting/points")).json()
    (point,) = question["points"]
    assert [one["text"] for one in point["entries"]] == [THREE]
    await gates.do(old, "decision", answer="take")
    assert await gates.in_project() == {TWO: "in_use", THREE: "out_of_date"}
    assert await gates.in_thread() == {TWO: "in_use", THREE: "out_of_date"}
