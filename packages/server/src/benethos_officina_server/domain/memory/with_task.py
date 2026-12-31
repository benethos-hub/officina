"""Write what comes with the task of an agent from the memory above it."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from benethos_officina_common.messaging.memory import (
    MAX_LINE,
    FindingOutcome,
    PointKind,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.reach import reach_of
from benethos_officina_server.domain.memory.wording import about_its_work
from benethos_officina_server.domain.points.lines import (
    cut_line,
    first_line,
    kind_of,
    of_entry,
    origin_in,
    what_for,
)
from benethos_officina_server.shared.memory import Point
from benethos_officina_server.shared.records import Agent

# The most characters of the first line of a point of a thread or an agent.
_FIRST_LINE = 200


async def from_memory(data: Transaction, agent: Agent) -> str | None:
    """Return what an agent begins with from the memory above it.

    These are the pinned entries, the directory of the others, the points of the thread
    and how many there are more.

    An agent gets of it what its type reads. Nothing comes when all levels are empty.
    """
    if agent.type.memory == "none":
        return None
    reach = await reach_of(data, agent)
    # Without an id a level is empty.
    of_project = await data.points.in_use(project_id=reach.project_id)
    of_thread = await data.points.in_use(thread_id=reach.thread_id)
    of_agents = await data.points.in_use(reach.agents_above)
    pinned = [one for one in reversed(of_project) if one.pinned]
    project = await data.projects.of_run(agent.run_id)
    entries = await _whole(data, pinned, 0 if project is None else project.pinned_size)
    whole = {one.id for one in pinned[: len(entries)]}
    others = [one for one in of_project if one.id not in whole]
    directory = _lines(others, 0 if project is None else project.directory_size)
    left_out = others[len(directory) :]
    # What an entry says does not come twice.
    gone = {one.id for one in left_out}
    known = {one.made_from for one in of_project if one.id not in gone}
    # What was wrong in a settled finding is mended, so nobody has to know it first.
    of_thread = [
        one
        for one in of_thread
        if one.id not in known and one.outcome != FindingOutcome.SETTLED
    ]
    size = 0 if project is None else project.thread_points_size
    shown = _lines(of_thread, size, _FIRST_LINE)
    parts = []
    if entries:
        parts += ["Pinned for every task of this project:", *entries]
    if directory:
        parts += [_directory_of(agent.type.tools), *directory]
    if shown:
        parts += ["From this thread, the newest first, each with one line:"]
        parts += shown
    left = _Left(
        entries=len(left_out),
        pinned=sum(one.pinned for one in left_out),
        points=len(of_thread) - len(shown),
        above=of_agents,
    )
    parts += left.written(agent.type.tools)
    return "\n".join(parts) or None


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


def first_lines(points: Sequence[Point], size: int) -> list[str]:
    """Write as many points as fit into a size, each with the first line of its text."""
    return _written(points, size, lambda one: cut_line(first_line(one), _FIRST_LINE))


def _lines(points: Sequence[Point], size: int, most: int = MAX_LINE) -> list[str]:
    """Write as many points as fit into a size, each with what it is for.

    ``most`` limits the first line of a text that stands in for it.
    """
    return _written(points, size, lambda one: what_for(one, most))


def _directory_of(tools: Collection[str]) -> str:
    how = " read_point returns one in full." if "read_point" in tools else ""
    return (
        "The memory of this project holds these entries, the newest first, each with"
        f" what it is for.{how}"
    )


def _written(
    points: Sequence[Point], size: int, say: Callable[[Point], str]
) -> list[str]:
    lines: list[str] = []
    for one in points:
        line = f"- {one.id}, {kind_of(one)}: {say(one)}"
        size -= len(line) + 1
        if size < 0:
            break
        lines.append(line)
    return lines


@dataclass(frozen=True, kw_only=True)
class _Left:
    """What an agent can read beyond what came with its task."""

    entries: int
    # How many of the entries are pinned and did not fit.
    pinned: int
    points: int
    above: Sequence[Point]

    def written(self, tools: Collection[str]) -> list[str]:
        lines = []
        counted = []
        if self.entries:
            pinned = f" ({self.pinned} of them pinned)" if self.pinned else ""
            counted.append(f"entries of the project: {self.entries}{pinned}")
        if self.points:
            counted.append(f"points of this thread: {self.points}")
        if counted:
            lines.append(f"There are more, {', '.join(counted)}.")
        if self.above:
            findings = sum(one.kind == PointKind.FINDING for one in self.above)
            text = f"Points of the agents above you: {len(self.above)}"
            text += f", findings among them: {findings}." if findings else "."
            lines.append(text)
        ways = {
            "search_memory": "search_memory finds points by words.",
            "list_points": "list_points lists those of one level.",
        }
        if lines:
            lines.append(" ".join(ways[one] for one in ways if one in tools))
        return [one for one in lines if one]
