"""Take back the newest decision on a point."""

from __future__ import annotations

from typing import Any

from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.points.decisions import Decision, set_fields
from benethos_officina_server.domain.points.pins import characters_over
from benethos_officina_server.shared.memory import Change, Point

_DECISIONS = {
    PointChange.WRITTEN,
    PointChange.REWORDED,
    PointChange.TAKEN_BACK,
    PointChange.PUT_TO_USE,
    PointChange.LEFT_OUT,
    PointChange.REPLACED,
    PointChange.OUT_OF_DATE,
    PointChange.BLOCKED,
    PointChange.PINNED,
    PointChange.UNPINNED,
}


class NothingToUndoError(Exception):
    """There is no decision on a point that can be taken back. The text says why."""


async def undo(data: Transaction, decision: Decision, point: Point) -> None:
    """Take back everything that the newest decision on a point did.

    The other points that it changed are then as before, too. One that is offered again
    waits for a person. The project of the point is locked.
    """
    newest = _newest(point, await _decided(data, point.id))
    done = await data.points.changes_in(newest.decision)
    fields: dict[int, dict[str, Any]] = {}
    # What was before the first step of the decision is written last and stays.
    for step in reversed(done):
        fields[step.point_id] = fields.get(step.point_id, {}) | step.before
    changed: list[tuple[Point, dict[str, Any]]] = []
    for number, before in sorted(fields.items()):
        steps = await _decided(data, number)
        one = await data.points.lock(number)
        if steps[-1].decision != newest.decision:
            raise NothingToUndoError(_changed_since(number, one))
        if one is not None and before:
            changed.append((one, before))
    # What takes a pin comes last. By then all that gives one up has done so.
    for one, before in sorted(changed, key=lambda pair: _is_pinned_then(*pair)):
        await _restore(data, decision, one, before)


def _changed_since(number: int, point: Point | None) -> str:
    """Say why a point that a decision changed with its own cannot be taken back."""
    if point is not None and point.level == PointLevel.THREAD:
        # A person decides on no point of a thread, so it cannot take that back first.
        return (
            f"Its thread changed point {number} since, so this cannot be taken back."
            " Block the entry or write another one in its place."
        )
    return (
        f"Point {number} was changed with it and once more since. Take that back first."
    )


async def _decided(data: Transaction, number: int) -> list[Change]:
    """Return what was done with a point that an undo has to keep to.

    None brings a removed original back. No decision on an entry changes the outcome of
    a point of a thread, so one that was set since stays.
    """
    aside = (PointChange.ORIGINAL_REMOVED, PointChange.OUTCOME_SET)
    return [
        one for one in await data.points.changes_of(number) if one.what not in aside
    ]


def _newest(point: Point, steps: list[Change]) -> Change:
    last = steps[-1] if steps else None
    if last is not None and last.what == PointChange.UNDONE:
        raise NothingToUndoError("The newest decision was taken back already.")
    if last is None or last.what not in _DECISIONS:
        raise NothingToUndoError(f"Nobody decided on point {point.id} yet.")
    # The server blocks one that says the same as a blocked entry. All else that it does
    # follows from the thread.
    if last.by == PointAuthor.SERVER and last.what != PointChange.BLOCKED:
        raise NothingToUndoError(
            f"The place of point {point.id} was lost in its thread. Use it again, if it"
            " holds."
        )
    return last


def _is_pinned_then(point: Point, before: dict[str, Any]) -> bool:
    return bool(before.get("pinned", point.pinned))


async def _restore(
    data: Transaction, decision: Decision, point: Point, before: dict[str, Any]
) -> None:
    if before.get("state") == PointState.OFFERED:
        before["for_person"] = True
    successor = before.get("replaced_by")
    if successor is not None and await data.points.one(successor) is None:
        # A clearing of the archives removed it.
        before["replaced_by"] = None
    if _is_pinned_then(point, before):
        # Others can have been pinned meanwhile, and its own words can be longer again.
        before["pinned"] = await characters_over(data, point, **before) is None
    await set_fields(data, decision, point, PointChange.UNDONE, **before)
