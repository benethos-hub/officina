"""What an agent gets of the entries of its project, some in full and others by line."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from benethos_officina_common.messaging.memory import MAX_LINE
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.wording import about_its_work
from benethos_officina_server.domain.points.lines import (
    kind_of,
    of_entry,
    origin_in,
    what_for,
)
from benethos_officina_server.shared.memory import Point
from benethos_officina_server.shared.records import Project


@dataclass(frozen=True, kw_only=True)
class Listed:
    """A point in a list, with what it is for."""

    point: Point
    says: str

    @property
    def written(self) -> str:
        """The line as an agent gets it."""
        return f"- {self.point.id}, {kind_of(self.point)}: {self.says}"


@dataclass(frozen=True, kw_only=True)
class Directory:
    """The entries in use of a project, as they come with a task."""

    # The pinned ones that come in full, each as an agent gets it.
    whole: tuple[str, ...]
    lines: tuple[Listed, ...]
    # What fits neither way.
    left_out: tuple[Point, ...]
    # How many characters the lines may have.
    most: int

    @property
    def size(self) -> int:
        """How many characters the lines have, the end of each included."""
        return sum(len(one.written) + 1 for one in self.lines)


async def directory_of(
    data: Transaction, project: Project | None, entries: Sequence[Point]
) -> Directory:
    """Divide the entries in use of a project, the newest first, by how they come."""
    pinned = [one for one in reversed(entries) if one.pinned]
    whole = await _whole(data, pinned, 0 if project is None else project.pinned_size)
    in_full = {one.id for one in pinned[: len(whole)]}
    others = [one for one in entries if one.id not in in_full]
    most = 0 if project is None else project.directory_size
    lines = listed(others, most)
    return Directory(
        whole=tuple(whole),
        lines=tuple(lines),
        left_out=tuple(others[len(lines) :]),
        most=most,
    )


def listed(
    points: Sequence[Point], size: int, say: Callable[[Point], str] | None = None
) -> list[Listed]:
    """Return as many points as fit into a size, the first ones first.

    ``say`` writes what stands behind the number of a point. Without it that is what the
    point is for.
    """
    lines: list[Listed] = []
    for point in points:
        says = what_for(point, MAX_LINE) if say is None else say(point)
        line = Listed(point=point, says=says)
        size -= len(line.written) + 1
        if size < 0:
            break
        lines.append(line)
    return lines


async def _whole(data: Transaction, pinned: Collection[Point], size: int) -> list[str]:
    """Write as many entries in full as fit into a size.

    The server checks their limit when an entry is pinned. What it writes with an entry
    can be longer later. So the limit is held here once more.
    """
    ids = {one.found_by for one in pinned if one.found_by is not None}
    origins = await data.points.origins(ids)
    lines = []
    for one in pinned:
        origin = origin_in(origins, one)
        line = of_entry(one, origin)
        size -= len(line) + 1
        if size < 0:
            break
        # What it says of its work goes away by itself. So it does not count.
        lines.append(" ".join([line, *about_its_work(one, origin)]))
    return lines
