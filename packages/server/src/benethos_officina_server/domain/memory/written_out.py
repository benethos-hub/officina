"""Write the memory of a project out, for a person who takes the project along.

No agent gets this. The notes of the coordinator are in it, and points that do not hold.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from itertools import batched
from typing import Any, Final
from uuid import UUID

from benethos_officina_common.states import PointAuthor, PointLevel, PointState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.points.lines import (
    about_its_work,
    came_from,
    kind_of,
    origin_in,
    piece_of,
    what_for,
)
from benethos_officina_server.shared import times
from benethos_officina_server.shared.archives import PartOfArchive, TextFile
from benethos_officina_server.shared.memory import (
    Change,
    Origin,
    Point,
    WrittenDirectory,
)

# So many points are held at a time.
_AT_ONCE: Final = 500
_LONGEST_WORDS: Final = 50
_OTHER_SIGNS: Final = re.compile(r"[^a-z0-9]+")
# The fields of a point that somebody wrote. The state before a step is told by the step
# before it.
_WORDS: Final = (
    "kind",
    "text",
    "line",
    "reason",
    "evidence",
    "outcome",
    "outcome_reason",
)
_PLACES: Final = {
    PointLevel.PROJECT: "project",
    PointLevel.THREAD: "threads",
    PointLevel.AGENT: "agents",
}


class MemoryWrittenOut:
    """Gives the memory of a project as Markdown, one file for each point."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of_project(self, project_id: UUID) -> PartOfArchive:
        """Return every point of a project, in whatever state it is.

        A point that is removed after this is missing among the files.
        """
        async with self._database.transaction() as data:
            numbers = await data.points.numbers_in(project_id)
            directory = await data.directories.written(project_id)
        return PartOfArchive(
            _about(len(numbers), directory is not None),
            self._files(project_id, numbers, directory),
        )

    async def _files(
        self,
        project_id: UUID,
        numbers: Sequence[int],
        directory: WrittenDirectory | None,
    ) -> AsyncIterator[TextFile]:
        if directory is not None:
            yield _directory(directory)
        for some in batched(numbers, _AT_ONCE, strict=False):
            for file in await self._some(project_id, some):
                yield file

    async def _some(self, project_id: UUID, numbers: tuple[int, ...]) -> list[TextFile]:
        async with self._database.transaction() as data:
            points = await data.points.numbered(numbers)
            changes = await data.points.changes_of(*numbers)
            agents = [one.found_by for one in points]
            agents += [one.agent_id for one in points]
            agents += [one.agent_id for one in changes]
            origins = await data.points.origins(
                {one for one in agents if one is not None}
            )
            threads = await data.threads.of_project(project_id)
        titles = {one.id: one.title for one in threads}
        steps: dict[int, list[Change]] = {}
        for one in changes:
            steps.setdefault(one.point_id, []).append(one)
        return [
            _file(point, steps.get(point.id, ()), origins, titles) for point in points
        ]


def _about(count: int, with_directory: bool) -> str:
    if count == 0:
        return "Its memory is empty."
    points = "the one point" if count == 1 else f"the {count} points"
    said = (
        f"The folder `memory` holds {points} of its memory, each in a file of its own."
        " A file says at its top whether the point is in use. One that is not is no"
        " valid knowledge."
    )
    if with_directory:
        said += " `memory/directory.md` holds the directory by subject."
    return said


def _directory(directory: WrittenDirectory) -> TextFile:
    day = times.of_this_machine(directory.written_at).date().isoformat()
    text = (
        "# The directory by subject\n\n"
        f"An agent wrote it on {day} from the entries that were in use then.\n\n"
        f"{directory.text}\n"
    )
    return TextFile("memory/directory.md", directory.written_at, text)


def _file(
    point: Point,
    steps: Sequence[Change],
    origins: Mapping[UUID, Origin],
    titles: Mapping[UUID, str],
) -> TextFile:
    parts = [
        f"# {what_for(point)}",
        "\n".join(f"- {one}" for one in _head(point, steps, origins, titles)),
        point.text,
    ]
    if point.reason:
        parts += ["## Why it matters", point.reason]
    if point.evidence:
        rests_on = "\n".join(f"- {piece_of(one)}" for one in point.evidence)
        parts += ["## What it rests on", rests_on]
    if point.outcome_reason:
        parts += ["## On its outcome", point.outcome_reason]
    if point.question:
        parts += ["## What a person was asked", point.question]
    if steps:
        parts += ["## Steps", "\n".join(_step(one, origins) for one in steps)]
    last = steps[-1].time if steps else point.created_at
    return TextFile(_path(point), last, "\n\n".join(parts) + "\n")


def _path(point: Point) -> str:
    place = "notes" if point.is_note else _PLACES[point.level]
    plain = unicodedata.normalize("NFKD", what_for(point).casefold())
    words = _OTHER_SIGNS.sub("-", plain.encode("ascii", "ignore").decode())
    words = words.strip("-")[:_LONGEST_WORDS].rstrip("-")
    return f"memory/{place}/{point.id}-{words or point.kind.value}.md"


def _head(
    point: Point,
    steps: Sequence[Change],
    origins: Mapping[UUID, Origin],
    titles: Mapping[UUID, str],
) -> Iterator[str]:
    pinned = ", pinned" if point.pinned else ""
    yield f"Point {point.id}, {kind_of(point)}, {_in_words(point.state)}{pinned}"
    yield f"Belongs to: {_whose(point, origins, titles)}"
    origin = origin_in(origins, point)
    if not point.is_note:
        yield came_from(point, origin)
    if point.state in (PointState.IN_USE, PointState.OFFERED):
        yield from about_its_work(point, origin)
    if steps:
        changed = times.of_this_machine(steps[-1].time)
        yield f"Last change: {changed.date().isoformat()}"
    if point.original_removed:
        yield "Its original was removed."
    elif point.made_from is not None:
        yield f"Made from point {point.made_from}"
    if point.corrects is not None:
        yield f"Corrects point {point.corrects}"
    if point.replaced_by is not None:
        yield f"Point {point.replaced_by} took its place"
    if point.for_person:
        yield "A person decides on it"


def _whose(
    point: Point, origins: Mapping[UUID, Origin], titles: Mapping[UUID, str]
) -> str:
    if point.is_note:
        return "the coordinator, who keeps it as a note"
    if point.agent_id is not None:
        origin = origins[point.agent_id]
        where = "" if origin.thread is None else f' of the thread "{origin.thread}"'
        return f"an agent of the type {origin.agent} in run {origin.place}{where}"
    if point.thread_id is not None:
        return f'the thread "{titles[point.thread_id]}"'
    return "the project"


def _step(step: Change, origins: Mapping[UUID, Origin]) -> str:
    """Write what was done with a point, and its words as they were before."""
    said = [f"- {step.time:%Y-%m-%d %H:%M} UTC, {_who(step, origins)}: "]
    said.append(_in_words(step.what))
    if step.reason:
        said.append(f"\n\n  Reason:\n\n{_quoted(step.reason)}")
    for name in _WORDS:
        if name in step.before:
            earlier = _quoted(_as_text(step.before[name]))
            said.append(f"\n\n  Before that, {_in_words(name)}:\n\n{earlier}")
    return "".join(said)


def _who(step: Change, origins: Mapping[UUID, Origin]) -> str:
    if step.by == PointAuthor.PERSON:
        # The user can be removed since.
        name = None if step.by_user is None else step.by_user.name
        return name or "a person"
    if step.by != PointAuthor.AGENT:
        return f"the {step.by.value}"
    agent = None if step.agent_id is None else origins.get(step.agent_id)
    return "an agent" if agent is None else f"an agent of the type {agent.agent}"


def _as_text(value: Any) -> str:
    if value is None or value in ("", ()):
        return "nothing"
    if isinstance(value, tuple):
        return "\n".join(map(piece_of, value))
    return str(value)


def _quoted(text: str) -> str:
    """Set a text apart, so that nothing in it reads like a part of the file."""
    return "\n".join(f"  > {line}".rstrip() for line in text.splitlines())


def _in_words(name: str) -> str:
    return name.replace("_", " ")
