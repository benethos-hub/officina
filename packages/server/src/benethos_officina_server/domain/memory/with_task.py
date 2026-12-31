"""Write what comes with the task of an agent from the memory above it."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from benethos_officina_common.messaging.memory import FindingOutcome, PointKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.reach import reach_of
from benethos_officina_server.domain.points.directory import (
    Directory,
    directory_of,
    listed,
)
from benethos_officina_server.domain.points.lines import (
    cut_line,
    first_line,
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
    project = await data.projects.of_run(agent.run_id)
    directory = await directory_of(data, project, of_project)
    # What an entry says does not come twice.
    unseen = directory.unseen
    known = {one.made_from for one in of_project if one.id not in unseen}
    # What was wrong in a settled finding is mended, so nobody has to know it first.
    of_thread = [
        one
        for one in of_thread
        if one.id not in known and one.outcome != FindingOutcome.SETTLED
    ]
    size = 0 if project is None else project.thread_points_size
    shown = listed(of_thread, size, lambda one: what_for(one, _FIRST_LINE))
    parts = []
    if directory.whole:
        parts += ["Pinned for every task of this project:", *directory.whole]
    parts += _in_lines(directory, agent.type.tools)
    if shown:
        parts += ["From this thread, the newest first, each with one line:"]
        parts += [one.written for one in shown]
    left = _Left(
        # What a directory by subject lacks is said below it.
        entries=len(directory.left_out) if directory.by_subject is None else 0,
        pinned=sum(one.pinned for one in directory.left_out),
        points=len(of_thread) - len(shown),
        above=of_agents,
    )
    parts += left.written(agent.type.tools)
    return "\n".join(parts) or None


def first_lines(points: Sequence[Point], size: int) -> list[str]:
    """Write as many points as fit into a size, each with the first line of its text."""
    lines = listed(points, size, lambda one: cut_line(first_line(one), _FIRST_LINE))
    return [one.written for one in lines]


def _in_lines(directory: Directory, tools: Collection[str]) -> list[str]:
    """Write the directory: the lines, or the subjects with what came since then."""
    how = " read_point returns one in full." if "read_point" in tools else ""
    lines = [one.written for one in directory.lines]
    if directory.by_subject is None:
        heading = (
            "The memory of this project holds these entries, the newest first, each"
            f" with what it is for.{how}"
        )
        return [heading, *lines] if lines else []
    parts = [
        "The memory of this project holds these entries, sorted by subject. Behind each"
        f" subject stand the numbers of its entries, or words that find them.{how}",
        directory.by_subject.text,
    ]
    if lines:
        parts += ["These came or changed since then, the newest first:", *lines]
    if directory.left_out:
        more = " more" if lines else ""
        parts.append(f"Came or changed since then{more}: {len(directory.left_out)}.")
    if directory.out_of_use:
        numbers = ", ".join(map(str, directory.out_of_use))
        parts.append(f"No longer in use: {numbers}.")
    return parts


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
