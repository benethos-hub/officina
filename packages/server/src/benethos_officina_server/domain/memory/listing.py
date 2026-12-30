"""Choose points of a project for a person."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.states import PointState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.reading import hits_in, words_in
from benethos_officina_server.shared.memory import Point


@dataclass(frozen=True, kw_only=True)
class WantedPoints:
    """What a point has to be so that it is listed. ``None`` leaves everything in."""

    state: PointState | None = None
    kind: PointKind | None = None
    pinned: bool | None = None
    # The thread in which it was found.
    thread_id: UUID | None = None
    # All of its words stand in the point, in its reason or in what it rests on.
    text: str = ""


@dataclass(frozen=True, kw_only=True)
class ChosenPoints:
    """Some points, whether older ones follow, and how many there are of each sort."""

    points: tuple[Point, ...]
    older: bool
    by_state: Counter[PointState]
    by_kind: Counter[PointKind]


async def choose(
    data: Transaction,
    project_id: UUID,
    wanted: WantedPoints,
    *,
    after: int | None,
    most: int,
) -> ChosenPoints:
    """Return points of a project, the newest first and those before ``after``."""
    points = [
        one
        for one in reversed(await data.points.of_project(project_id))
        if _fits(one, wanted)
    ]
    if wanted.thread_id is not None:
        points = await _found_in(data, points, wanted.thread_id)
    of_kind = [one for one in points if wanted.kind in (None, one.kind)]
    of_state = [one for one in points if wanted.state in (None, one.state)]
    fitting = [
        one
        for one in of_state
        if wanted.kind in (None, one.kind) and (after is None or one.id < after)
    ]
    return ChosenPoints(
        points=tuple(fitting[:most]),
        older=len(fitting) > most,
        by_state=Counter(one.state for one in of_kind),
        by_kind=Counter(one.kind for one in of_state),
    )


def _fits(point: Point, wanted: WantedPoints) -> bool:
    words = words_in(wanted.text)
    return wanted.pinned in (None, point.pinned) and hits_in(point, words) == len(words)


async def _found_in(
    data: Transaction, points: Sequence[Point], thread_id: UUID
) -> list[Point]:
    ids = {one.found_by for one in points if one.found_by is not None}
    origins = await data.points.origins(ids)
    return [
        one
        for one in points
        if one.found_by in origins and origins[one.found_by].thread_id == thread_id
    ]
