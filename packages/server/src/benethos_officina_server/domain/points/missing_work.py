"""Say whether the work that an entry of the memory speaks of is missing."""

from __future__ import annotations

from benethos_officina_common.points import WorkMissing
from benethos_officina_common.states import PointLevel, ResultState, ThreadKind
from benethos_officina_server.shared.memory import Origin, Point

# New threads start with the work, or the thread left none.
_NOT_MISSING = (ResultState.BROUGHT_IN, ResultState.NOTHING)


def work_missing(point: Point, origin: Origin | None) -> WorkMissing | None:
    """Say why new threads start without the work of the thread of an entry.

    Where the project does not move that start, nobody knows what a person brought in.
    Then nothing is said, unless the thread was given up.
    """
    if point.level != PointLevel.PROJECT or origin is None:
        return None
    if origin.thread_kind != ThreadKind.WORK:
        return None
    if origin.result_taken is False:
        return "given_up"
    if origin.moves_start and origin.result not in _NOT_MISSING:
        return "not_in"
    return None
