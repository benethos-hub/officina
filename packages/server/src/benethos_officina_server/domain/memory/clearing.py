"""Say what the archives of a project hold, and clear them when a person asks for it."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.states import PointChange, PointLevel, PointState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.refusals import PointRefusedError
from benethos_officina_server.domain.points.decisions import Decision
from benethos_officina_server.shared.memory import PointInArchives

# How far a clearing goes. The second holds the first.
Cleared = Literal["unreferenced", "with_originals"]


@dataclass(frozen=True, kw_only=True)
class Clearing:
    """What a clearing would remove."""

    numbers: tuple[int, ...]
    size: int
    # The points that stay and lose what they were made from.
    lose_original: tuple[int, ...]

    @property
    def seen(self) -> str:
        """Name exactly these points in a short text."""
        named = ",".join(map(str, self.numbers))
        return hashlib.sha256(named.encode()).hexdigest()


@dataclass(frozen=True, kw_only=True)
class Archive:
    """What the archives of a project hold, and what could go."""

    points: int
    size: int
    limit: int
    unreferenced: Clearing
    with_originals: Clearing

    @property
    def full(self) -> bool:
        return is_full(self.size, self.limit)


def is_full(size: int, limit: int) -> bool:
    """Say whether archives of a size have reached what their project allows."""
    return size >= limit


async def archive_of(data: Transaction, project_id: UUID, limit: int) -> Archive:
    """Count what the archives of a project hold, and what each clearing removes."""
    points = await data.archives.every(project_id)
    archived = [one for one in points if one.archived]
    return Archive(
        points=len(archived),
        size=sum(one.size for one in archived),
        limit=limit,
        unreferenced=_clearing(points, "unreferenced"),
        with_originals=_clearing(points, "with_originals"),
    )


async def clear(
    data: Transaction, project_id: UUID, what: Cleared, seen: str, decision: Decision
) -> None:
    """Remove what a clearing said that it would remove.

    The project is locked. Raise ``PointRefusedError`` when something else would go now.
    """
    clearing = _clearing(await data.archives.every(project_id), what)
    if clearing.seen != seen:
        raise PointRefusedError(
            "What would be removed is not the same any more. Nothing was removed. Look"
            " at it once more."
        )
    for number in clearing.lose_original:
        before = {"original_removed": False}
        step = decision.step(number, PointChange.ORIGINAL_REMOVED, before)
        await data.points.change(step, {"original_removed": True})
    await data.archives.remove(clearing.numbers)


def _clearing(points: Sequence[PointInArchives], what: Cleared) -> Clearing:
    """Choose what goes. Of a thread that is open or at work only old notes do."""
    goes = _unreferenced(points)
    if what == "with_originals":
        goes |= _originals(points)
    gone = [one for one in points if one.id in goes]
    return Clearing(
        numbers=tuple(one.id for one in gone),
        size=sum(one.size for one in gone),
        lose_original=tuple(
            one.id for one in points if one.made_from in goes and one.id not in goes
        ),
    )


def _unreferenced(points: Sequence[PointInArchives]) -> set[int]:
    """Return the points of agents and the notes that nothing refers to."""
    kept = _with_originals_of(points, (one for one in points if not _can_go(one)))
    return {one.id for one in points if one.id not in kept}


def _originals(points: Sequence[PointInArchives]) -> set[int]:
    """Return the originals that nothing in use needs.

    An entry out of use refers to them, or the memory of a closed thread. A point of
    such a thread that no entry was made from stays. It is an original of nothing.
    """
    needed = _with_originals_of(points, (one for one in points if _needs(one)))
    of_entries = {one.made_from for one in points if one.level == PointLevel.PROJECT}
    return {
        one.id
        for one in points
        if one.id not in needed
        and one.level != PointLevel.PROJECT
        and one.at_rest
        and (one.level == PointLevel.AGENT or one.id in of_entries)
    }


def _needs(point: PointInArchives) -> bool:
    """Say whether a point keeps its original in every case."""
    if point.level == PointLevel.PROJECT:
        return point.state in (PointState.IN_USE, PointState.OFFERED)
    return not point.at_rest


def _can_go(point: PointInArchives) -> bool:
    # Of the points at the level of a thread only a note is made from nothing.
    can = point.level == PointLevel.AGENT or point.kind == PointKind.NOTE
    return can and point.archived and point.at_rest


def _with_originals_of(
    points: Sequence[PointInArchives], first: Iterable[PointInArchives]
) -> set[int]:
    """Return points and everything that they were made from, over all steps."""
    made_from = {one.id: one.made_from for one in points}
    found: set[int] = set()
    for one in first:
        number: int | None = one.id
        while number is not None and number not in found:
            found.add(number)
            number = made_from.get(number)
    return found
