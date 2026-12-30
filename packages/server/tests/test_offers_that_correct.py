"""An offer names the entry whose place its point takes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.memory import (
    LeavePoints,
    ListPoints,
    MarkOutOfDate,
    ReadPoint,
    TakeInPoint,
)
from benethos_officina_common.states import PointState
from benethos_officina_server.domain.catalog import Catalog

OFFERED = ListPoints(level="offered", point_kind=None, after=None)


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


def _take(point: int, replaces: int | None = None) -> TakeInPoint:
    return TakeInPoint(point=point, text=None, reason="So.", replaces=replaces)


async def _in_its_thread(project: Any, thread_id: UUID, text: str) -> int:
    """Return the number that a point has in its thread."""
    (found,) = [one for one in await project.of_thread(thread_id) if one.text == text]
    return int(found.id)


async def _correct(project: Any, thread_id: UUID, corrects: int, text: str) -> Any:
    """Begin a run of a thread and mark a point that corrects another one."""
    run = await project.begin(thread_id)
    await run.mark(text=text, corrects=corrects)
    return run


async def _newest(project: Any) -> Any:
    return (await project.entries())[-1]


async def test_an_offer_names_the_entry_that_took_the_place_while_its_run_worked(
    project: Any,
) -> None:
    thread_id = await project.thread()
    (two,) = await project.leave(thread_id, "Two gates.")
    (three,) = await project.leave(await project.thread("Gates"), "Three gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(two))
    of_thread = await _in_its_thread(project, thread_id, "Two gates.")
    run = await _correct(project, thread_id, of_thread, "Four gates.")
    await coordinator.told(_take(three, replaces=two))
    await coordinator.family.finish(coordinator.root)
    await run.family.finish(run.root)

    offer = await _newest(project)
    assert (offer.text, offer.corrects) == ("Four gates.", two)
    said = (
        f"It corrects entry {two}, which is not in use any more. Entry {three} took its"
        " place."
    )
    coordinator, told = await project.coordinate()
    assert said in told
    # The coordinator sees the same when it looks again.
    assert said in await coordinator.told(OFFERED)
    assert said in await coordinator.told(ReadPoint(point=offer.id))


async def test_an_offer_names_the_entry_that_an_earlier_point_of_its_line_corrects(
    project: Any,
) -> None:
    (entry,) = await project.leave(await project.thread("Gates"), "Two gates.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(entry))
    await coordinator.family.finish(coordinator.root)
    thread_id = await project.thread()
    run = await _correct(project, thread_id, entry, "Three gates.")
    await run.family.finish(run.root)
    earlier = await _newest(project)
    assert earlier.corrects == entry

    number = await _in_its_thread(project, thread_id, "Three gates.")
    run = await _correct(project, thread_id, number, "Four gates.")
    await run.family.finish(run.root)
    assert (await project.entry(earlier.id))[0].state == PointState.OUT_OF_DATE
    offer = await _newest(project)
    assert (offer.text, offer.corrects) == ("Four gates.", entry)
    coordinator, told = await project.coordinate()
    said = f"When you take it in, it takes the place of entry {entry}."
    assert said in told
    assert said in await coordinator.told(OFFERED)
    assert said in await coordinator.told(ReadPoint(point=offer.id))
    await coordinator.told(_take(offer.id))
    assert (await project.entry(entry))[0].replaced_by == offer.id


@pytest.mark.parametrize("out_of_date", [True, False])
async def test_an_offer_says_when_nothing_holds_that_it_corrects(
    project: Any, out_of_date: bool
) -> None:
    thread_id = await project.thread()
    (two,) = await project.leave(thread_id, "Two gates.")
    number = await _in_its_thread(project, thread_id, "Two gates.")
    run = await _correct(project, thread_id, number, "Four gates.")
    coordinator, _ = await project.coordinate()
    if out_of_date:
        await coordinator.told(_take(two))
        await coordinator.told(MarkOutOfDate(point=two, reason="Rebuilt."))
    else:
        await coordinator.told(LeavePoints(points=(two,), reason="No."))
    await coordinator.family.finish(coordinator.root)
    await run.family.finish(run.root)
    offer = await _newest(project)
    assert offer.corrects == (two if out_of_date else None)
    _, told = await project.coordinate()
    said = f"It corrects entry {two}, which is not in use any more."
    assert (said in told) is out_of_date
