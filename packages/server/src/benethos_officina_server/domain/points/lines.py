"""Write a point as one line."""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from benethos_officina_common.messaging.memory import (
    MAX_LINE,
    Evidence,
    FindingOutcome,
)
from benethos_officina_common.states import PointLevel
from benethos_officina_server.shared.memory import Origin, Point


def of_entry(point: Point, origin: Origin | None) -> str:
    """Write an entry of a project with everything that comes with a task."""
    return f"{with_reason(point)} {came_from(point, origin)}"


def with_reason(point: Point) -> str:
    line = f"- {point.id}, {kind_of(point)}: {in_one_line(point.text)}"
    if point.reason:
        line += f" Why it matters: {in_one_line(point.reason)}"
    if point.evidence:
        line += f" It rests on: {', '.join(map(piece_of, point.evidence))}."
    return line


def origin_in(origins: Mapping[UUID, Origin], point: Point) -> Origin | None:
    return None if point.found_by is None else origins.get(point.found_by)


def kind_of(point: Point) -> str:
    if point.outcome is None:
        return point.kind.value
    outcome: FindingOutcome = point.outcome
    return f"{point.kind.value} ({outcome.value})"


def came_from(point: Point, origin: Origin | None) -> str:
    day = point.created_at.date().isoformat()
    if point.found_by is None:
        return f"A person wrote it on {day}."
    if origin is None:
        return f"It is from {day}."
    where = ""
    if origin.thread is not None:
        where = f' in run {origin.place} of the thread "{in_one_line(origin.thread)}"'
    return f"An agent of the type {origin.agent} found it{where}. It is from {day}."


def piece_of(evidence: Evidence) -> str:
    said = in_one_line(evidence.text)
    return f'"{said}"' if evidence.sort == "words" else f"{evidence.sort} {said}"


def about_its_work(point: Point, origin: Origin | None) -> list[str]:
    """Say when an entry of a project can speak of work that nobody finds there."""
    missing = None if origin is None else origin.work_missing
    if point.level != PointLevel.PROJECT or missing is None:
        return []
    return [_WORK_MISSING[missing]]


_WORK_MISSING = {
    "not_in": "The result of its thread is not brought in yet.",
    "given_up": "Its thread was given up, so its work is not part of the project.",
}


def what_for(point: Point, most: int = MAX_LINE) -> str:
    """Return the line of a point, or the first line of its text when it has none.

    ``most`` limits the first line of the text.
    """
    if point.line:
        return in_one_line(point.line)
    return cut_line(first_line(point), most)


def first_line(point: Point) -> str:
    lines = (one for one in point.text.splitlines() if one.strip())
    return in_one_line(next(lines, ""))


def in_one_line(text: str) -> str:
    return " ".join(text.split())


def cut_line(line: str, size: int) -> str:
    """Cut a line to a size, so that it stays one line."""
    return line if len(line) <= size else line[: size - len(_CUT)] + _CUT


_CUT = " [...]"
