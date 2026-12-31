"""What an agent reads of the memory: a search, the lists and one point whole."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from uuid import UUID

from benethos_officina_common.messaging.memory import (
    ListPoints,
    PointKind,
    ReadChild,
    ReadPoint,
    SearchMemory,
)
from benethos_officina_common.states import PointLevel, PointState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.notes import (
    Note,
    note_in_a_list,
    notes_in,
    whole_note,
)
from benethos_officina_server.domain.memory.reach import Reach, reach_of, readable
from benethos_officina_server.domain.memory.wording import (
    INFORMATION,
    about_its_place,
    in_a_list,
    whole_point,
)
from benethos_officina_server.domain.points.lines import origin_in
from benethos_officina_server.domain.points.offering import entries_corrected
from benethos_officina_server.shared.memory import Origin, Point
from benethos_officina_server.shared.records import Agent

# How many points a search returns, and how many characters of each around the hit.
_HITS = 10
_AROUND = 300
# How many points one page of a list has at most, and how many characters.
_POINTS = 20
_CHARACTERS = 8_000


async def search(data: Transaction, agent: Agent, asked: SearchMemory) -> str:
    """Look for words in the points in use of the levels above an agent."""
    reach = await reach_of(data, agent)
    above = await data.points.in_use(
        reach.agents_above, reach.thread_id, reach.project_id
    )
    words = words_in(asked.words)
    fitting = found_in(above, words)
    if not fitting:
        return "No point above you holds these words. Other words may find one."
    shown = fitting[:_HITS]
    origins = await _origins(data, shown)
    lines = [
        in_a_list(one, reach, origin_in(origins, one), _around(one, words))
        for one in shown
    ]
    if len(fitting) > _HITS:
        lines.append(
            f"{len(fitting) - _HITS} more fit. Search for more words to narrow it."
        )
    return "\n".join([INFORMATION, *lines])


async def list_points(data: Transaction, agent: Agent, asked: ListPoints) -> str:
    """List the points in use of one level, the newest first."""
    reach = await reach_of(data, agent)
    if asked.level == "thread" and reach.notes_in is not None:
        return await _list_console(data, reach, reach.notes_in, asked)
    match asked.level:
        case "own":
            points = await data.points.in_use([agent.id])
        case "tree" if reach.agents_above:
            points = await data.points.in_use(reach.agents_above)
        case "thread" if reach.thread_id is not None:
            points = await data.points.in_use(thread_id=reach.thread_id)
        case "project" if reach.project_id is not None:
            points = await data.points.in_use(project_id=reach.project_id)
        case "offered" if reach.console and reach.project_id is not None:
            of_project = await data.points.of_project(reach.project_id)
            # A person decides on the others.
            points = [one for one in reversed(of_project) if is_open_offer(one)]
        case _:
            raise PointRefusedError(
                f'There is no level "{asked.level}" above you that you read.'
            )
    if asked.point_kind is not None:
        points = [one for one in points if one.kind == asked.point_kind]
    origins = await _origins(data, points)
    of_others = asked.level != "own"
    if asked.level != "offered":
        return _page(points, reach, asked.after, origins, of_others=of_others)
    points = _behind(points, asked.after)
    places = {
        one.id: about_its_place(await entries_corrected(data, one))
        for one in points[:_POINTS]
    }
    return _page(points, reach, asked.after, origins, places, of_others=of_others)


async def _list_console(
    data: Transaction, reach: Reach, console_id: UUID, asked: ListPoints
) -> str:
    """List the notes of the coordinator, and behind them what else lies there.

    All notes stand on the first page. Nobody else wrote them, but for a person.
    """
    notes = [] if asked.after is not None else await notes_in(data, console_id)
    if asked.point_kind not in (None, PointKind.NOTE):
        notes = []
    # A type that does not read its thread gets the notes alone.
    points = await data.points.in_use(thread_id=reach.thread_id)
    if asked.point_kind is not None:
        points = [one for one in points if one.kind == asked.point_kind]
    lines = [note_in_a_list(one) for one in notes]
    if points or not lines:
        lines.append(_page(points, reach, asked.after, {}, of_others=True))
    return "\n".join(lines)


async def read_child(data: Transaction, agent: Agent, asked: ReadChild) -> str:
    """List the points in use of an agent that this one spawned."""
    reach = await reach_of(data, agent)
    if asked.child not in reach.children:
        raise PointRefusedError("You spawned no agent with this id.")
    points = await data.points.in_use([asked.child])
    return _page(points, reach, asked.after, {}, of_others=True)


async def read_point(data: Transaction, agent: Agent, asked: ReadPoint) -> str:
    """Return a point whole."""
    reach = await reach_of(data, agent)
    point = await readable(data, reach, asked.point)
    if point is None:
        # It does not say whether there is one that the agent may not read.
        raise PointRefusedError(f"There is no point {asked.point} that you can read.")
    if point.is_note:
        changes = await data.points.changes_of(point.id)
        return whole_note(Note(point, tuple(changes)))
    origins = await data.points.origins_of([point])
    is_offer = point.state == PointState.OFFERED
    corrected = await entries_corrected(data, point) if is_offer else []
    text = whole_point(point, reach, origin_in(origins, point), corrected)
    return text if point.agent_id == agent.id else f"{INFORMATION}\n\n{text}"


async def _origins(data: Transaction, points: Sequence[Point]) -> dict[UUID, Origin]:
    """Return where the entries of a project come from."""
    return await data.points.origins_of(
        [one for one in points if one.level == PointLevel.PROJECT]
    )


async def found_in_thread(
    data: Transaction, points: Sequence[Point], thread_id: UUID
) -> list[Point]:
    """Return the points that an agent of a thread found."""
    origins = await data.points.origins_of(points)
    return [
        one
        for one in points
        if one.found_by in origins and origins[one.found_by].thread_id == thread_id
    ]


def is_open_offer(point: Point) -> bool:
    """Say whether the coordinator is to decide on a point."""
    return point.state == PointState.OFFERED and not point.for_person


def _page(
    points: Sequence[Point],
    reach: Reach,
    after: int | None,
    origins: Mapping[UUID, Origin],
    places: Mapping[int, str] = MappingProxyType({}),
    *,
    of_others: bool,
) -> str:
    """Write as many points as fit into one answer, behind the one named last.

    ``places`` says of an offer what becomes of the entry that it corrects.
    """
    rest = _behind(points, after)
    if not rest:
        return "There is no point." if after is None else "There is no further point."
    lines: list[str] = []
    for one in rest[:_POINTS]:
        line = in_a_list(one, reach, origin_in(origins, one))
        line = " ".join(filter(None, [line, places.get(one.id)]))
        if lines and sum(map(len, lines)) + len(line) > _CHARACTERS:
            break
        lines.append(line)
    left = len(rest) - len(lines)
    if left:
        last = rest[len(lines) - 1].id
        lines.append(f"{left} more follow. Ask again with {last} as after.")
    return "\n".join([INFORMATION, *lines] if of_others else lines)


def _behind(points: Sequence[Point], after: int | None) -> list[Point]:
    return [one for one in points if after is None or one.id < after]


def words_in(text: str) -> list[str]:
    """Return the words of a search, each once. A mark around one does not count."""
    words = (one.strip(".,;:!?\"'`()[]{}") for one in text.casefold().split())
    return list(dict.fromkeys(one for one in words if one))


def found_in(points: Sequence[Point], words: Sequence[str]) -> list[Point]:
    """Return the points that a search finds. Those with the most words come first.

    A point has to hold at least half of the words.
    """
    hits = [(number, one) for one in points if (number := hits_in(one, words)) > 0]
    fitting = [hit for hit in hits if hit[0] * 2 >= len(words)]
    return [one for _, one in sorted(fitting, key=lambda hit: -hit[0])]


def hits_in(point: Point, words: Sequence[str]) -> int:
    parts = [
        point.text,
        point.line,
        point.reason,
        *(one.text for one in point.evidence),
    ]
    whole = "\n".join(parts).casefold()
    return sum(word in whole for word in words)


def _around(point: Point, words: Sequence[str]) -> str:
    """Return the part of a text around the first word that it holds."""
    text = point.text
    if len(text) <= _AROUND:
        return text
    found = [at for word in words if (at := text.casefold().find(word)) >= 0]
    begin = max(0, min(found, default=0) - _AROUND // 3)
    end = begin + _AROUND
    return f"{'…' if begin else ''}{text[begin:end]}{'…' if end < len(text) else ''}"
