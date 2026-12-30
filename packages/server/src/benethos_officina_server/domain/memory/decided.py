"""Say what was decided on a point, by whom and why."""

from __future__ import annotations

from collections.abc import Collection

from benethos_officina_common.states import PointAuthor, PointChange
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.memory import Point

_DECISIONS = {
    PointChange.PUT_TO_USE: "was taken in",
    PointChange.LEFT_OUT: "was left out",
    PointChange.REPLACED: "is out of date",
    PointChange.OUT_OF_DATE: "is out of date",
    PointChange.BLOCKED: "was blocked",
}
_BY = {
    PointAuthor.AGENT: "an agent",
    PointAuthor.COORDINATOR: "the coordinator",
    PointAuthor.PERSON: "a person",
    PointAuthor.SERVER: "the server",
}


async def what_was_decided(data: Transaction, point: Point, *, to_person: bool) -> str:
    """The first decision on a point holds. Say what it was and whose.

    It is said to a person or to the coordinator.
    """
    steps = await data.points.changes_of(point.id)
    decided = [one for one in steps if one.what in _DECISIONS]
    text = f"It was decided on point {point.id} already."
    if not decided:
        return text
    last = decided[-1]
    by_you = last.by == PointAuthor.COORDINATOR and not to_person
    text += f" It {_DECISIONS[last.what]}, by {'you' if by_you else _BY[last.by]}."
    return f"{text} The reason was: {last.reason}" if last.reason else text


async def last_reasons(data: Transaction, points: Collection[Point]) -> dict[int, str]:
    """Return why it was decided on points as it was, by their numbers."""
    steps = await data.points.changes_of(*(one.id for one in points))
    return {one.point_id: one.reason for one in steps if one.what in _DECISIONS}
