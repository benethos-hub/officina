"""What an agent gets of the entries of its project, some in full and others by line."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from benethos_officina_common.messaging.memory import MAX_LINE
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.points.lines import (
    about_its_work,
    kind_of,
    of_entry,
    origin_in,
    what_for,
)
from benethos_officina_server.shared.memory import Point, WrittenDirectory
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
    # Every other one. When an agent sorted them by subject, those that came or changed
    # since then.
    lines: tuple[Listed, ...]
    # What of these did not fit.
    left_out: tuple[Point, ...]
    # Whether every entry comes in full or with its line.
    fits: bool
    # The entries that do not come in full, the newest first.
    others: tuple[Point, ...]
    # What an agent sorted by subject, and the entries that it names out of use.
    by_subject: WrittenDirectory | None = None
    out_of_use: tuple[int, ...] = ()
    # How many characters the lines may have.
    most: int

    @property
    def unseen(self) -> set[int]:
        """The entries that come neither in full nor with their line."""
        return {one.id for one in self.others} - {one.point.id for one in self.lines}

    @property
    def size(self) -> int:
        """How many characters the lines have, the end of each included."""
        return sum(len(one.written) + 1 for one in self.lines)


async def directory_of(
    data: Transaction, project: Project | None, entries: Sequence[Point]
) -> Directory:
    """Divide the entries in use of a project, the newest first, by how they come.

    While all their lines fit, a directory by subject is not used.
    """
    pinned = [one for one in reversed(entries) if one.pinned]
    whole = await _whole(data, pinned, 0 if project is None else project.pinned_size)
    in_full = {one.id for one in pinned[: len(whole)]}
    others = [one for one in entries if one.id not in in_full]
    most = 0 if project is None else project.directory_size
    lines = listed(others, most)
    fits = len(lines) == len(others)
    written = None
    # A size of 0 leaves the directory out.
    if project is not None and not fits and most > 0:
        written = await data.directories.written(project.id)
    named: set[int] = set()
    in_lines = others
    if project is not None and written is not None:
        changed = await data.directories.changed(project.id, written.reaches_to)
        in_lines = [one for one in others if one.id in changed]
        lines = listed(in_lines, most)
        named = {number for one in written.subjects for number in one.entries}
    return Directory(
        whole=tuple(whole),
        lines=tuple(lines),
        left_out=tuple(in_lines[len(lines) :]),
        fits=fits,
        others=tuple(others),
        by_subject=written,
        out_of_use=tuple(sorted(named - {one.id for one in entries})),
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
