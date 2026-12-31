"""Whose place a point takes when a person puts it to use.

A point has a place in its project. What it was made from has one in its thread.
"""

from __future__ import annotations

from benethos_officina_common.states import PointChange, PointLevel, PointState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.points.decisions import Decision, set_fields
from benethos_officina_server.domain.points.offering import standing_for
from benethos_officina_server.shared.memory import Point


async def entries_that_go(data: Transaction, point: Point) -> list[Point]:
    """Return the points of the project whose place a point takes.

    The point was offered, left out or is out of date. For every other one nothing comes
    back. It takes the place of an entry in use that it corrects, that the coordinator
    named or that took its own place, and of what its thread put in its place. That can
    be an offer on which nobody decided yet. When there is none, the entries that it
    speaks of come back as they are.
    """
    if point.level != PointLevel.PROJECT or point.project_id is None:
        return []
    if point.state in (PointState.OFFERED, PointState.LEFT_OUT):
        named = {one for one in (point.corrects, point.against) if one is not None}
    elif point.state == PointState.OUT_OF_DATE:
        named = {point.id}
    else:
        return []
    lines = [await standing_for(data, one, point.project_id) for one in sorted(named)]
    goes = [line[-1] for line in lines if line and line[-1].state == PointState.IN_USE]
    goes += await _from_its_thread(data, point)
    found = {one.id: one for one in goes if one.id != point.id}
    speaks_of = [line[0] for line in lines if line and line[0].id != point.id]
    return list(found.values()) or speaks_of


async def take_place_in_thread(
    data: Transaction, decision: Decision, entry: Point, *, both_hold: bool
) -> None:
    """Put the point of a thread back to use that lost its place.

    An entry that is put to use was made from it. What its thread put in its place goes,
    unless both hold.
    """
    below = await _below(data, entry)
    if below is None or below.state != PointState.OUT_OF_DATE:
        return
    after = await _after_in_thread(data, below)
    if after is None and not await _went_with(data, below, entry):
        return
    if after is not None and not both_hold and after.state == PointState.IN_USE:
        gone = {"state": PointState.OUT_OF_DATE, "replaced_by": entry.id}
        await set_fields(data, decision, after, PointChange.REPLACED, **gone)
    back = {"state": PointState.IN_USE, "replaced_by": None}
    await set_fields(data, decision, below, PointChange.PUT_TO_USE, **back)


async def _went_with(data: Transaction, below: Point, entry: Point) -> bool:
    """Say whether the point of a thread lost its place together with its entry."""
    lost = {one.decision for one in await data.points.changes_of(entry.id)}
    return (await data.points.changes_of(below.id))[-1].decision in lost


async def _from_its_thread(data: Transaction, entry: Point) -> list[Point]:
    """Return the entry or the open offer of what its thread put in its place."""
    below = await _below(data, entry)
    after = None if below is None else await _after_in_thread(data, below)
    if after is None or entry.project_id is None:
        return []
    if after.replaced_by is not None:
        # An entry of the project took the place of that one.
        line = await standing_for(data, after.replaced_by, entry.project_id)
        return [one for one in line[-1:] if one.state == PointState.IN_USE]
    decided = (PointState.IN_USE, PointState.OFFERED)
    return [
        one
        for one in await data.points.made_from([after.id])
        if one.level == PointLevel.PROJECT and one.state in decided
    ]


async def _below(data: Transaction, entry: Point) -> Point | None:
    """Return the point of a thread that an entry was made from.

    It takes no lock. Who writes holds the project, and who reads holds up nobody.
    """
    if entry.made_from is None:
        return None
    below = await data.points.one(entry.made_from)
    return None if below is None or below.level != PointLevel.THREAD else below


async def _after_in_thread(data: Transaction, point: Point) -> Point | None:
    """Return the newest point of a thread that took the place of another one there."""
    newest, seen = None, {point.id}
    while point.replaced_by is not None and point.replaced_by not in seen:
        seen.add(point.replaced_by)
        after = await data.points.one(point.replaced_by)
        if after is None or after.level != PointLevel.THREAD:
            break
        newest = point = after
    return newest
