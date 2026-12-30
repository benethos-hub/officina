"""The coordinator decides on what threads offer to the memory of its project."""

from __future__ import annotations

from uuid import UUID

from agent_xt_common.messaging.console import Mode
from agent_xt_common.messaging.memory import (
    LeavePoints,
    ListUndecided,
    MarkOutOfDate,
    TakeInPoint,
)
from agent_xt_common.states import PointAuthor, PointChange, PointLevel, PointState
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.memory.errors import PointRefusedError
from agent_xt_server.domain.memory.own import refuse_long_text, refuse_secrets
from agent_xt_server.domain.memory.reading import is_open_offer
from agent_xt_server.domain.memory.wording import (
    write_offered,
    write_undecided,
    write_verdicts,
)
from agent_xt_server.domain.points.decisions import (
    Decision,
    lose_place,
    put_to_use,
    set_fields,
)
from agent_xt_server.domain.points.offering import touched_entry
from agent_xt_server.shared.memory import Point
from agent_xt_server.shared.records import Agent, Project, Run

OfferRequest = TakeInPoint | LeavePoints | MarkOutOfDate | ListUndecided

# The most characters of the offered points that come with a run, and of what a person
# decided.
_OFFERED = 8_000
_DECIDED = 3_000


async def decide(
    data: Transaction, project: Project, agent: Agent, asked: OfferRequest
) -> str:
    """Do what the coordinator of a project asks. The project is locked."""
    match asked:
        case ListUndecided():
            offers = await data.points.of_project(project.id)
            return write_undecided(
                [
                    one
                    for one in offers
                    if is_open_offer(one) and one.told_in == agent.run_id
                ]
            )
        case TakeInPoint():
            return await _take_in(data, project, agent, asked)
        case LeavePoints():
            return await _leave_out(data, project, agent, asked)
        case MarkOutOfDate():
            return await _mark_out_of_date(data, project, agent, asked)


async def _take_in(
    data: Transaction, project: Project, agent: Agent, asked: TakeInPoint
) -> str:
    offer = await _offered(data, project, asked.point)
    if asked.text is not None:
        refuse_long_text(offer.kind, asked.text)
    refuse_secrets([asked.text or "", asked.reason])
    touched = await touched_entry(data, offer)
    replaced = {} if touched is None else {touched.id: touched}
    if asked.replaces is not None:
        entry = await entry_in_use(data, project, asked.replaces)
        replaced[entry.id] = entry
    decision = _by(agent, asked.reason)
    await put_to_use(
        data, decision, offer, text=asked.text, replaces=list(replaced.values())
    )
    said = [f"Point {offer.id} is in the memory of the project."]
    said += [f"Point {number} is out of date." for number in sorted(replaced)]
    return " ".join(said)


async def _leave_out(
    data: Transaction, project: Project, agent: Agent, asked: LeavePoints
) -> str:
    """Leave points out. Either all of them are or none."""
    refuse_secrets([asked.reason])
    numbers = dict.fromkeys(asked.points)
    offers = [await _offered(data, project, number) for number in numbers]
    decision = _by(agent, asked.reason)
    for one in offers:
        new = {"state": PointState.LEFT_OUT}
        await set_fields(data, decision, one, PointChange.LEFT_OUT, **new)
    return "They are left out. Their threads keep them."


async def _mark_out_of_date(
    data: Transaction, project: Project, agent: Agent, asked: MarkOutOfDate
) -> str:
    if project.memory == Mode.MANUAL:
        raise PointRefusedError(
            "In this project a person decides what the memory holds. Tell the person."
        )
    refuse_secrets([asked.reason])
    entry = await entry_in_use(data, project, asked.point)
    await lose_place(data, _by(agent, asked.reason), entry)
    return f"Point {entry.id} is out of date. No agent reads it any more."


async def entry_in_use(data: Transaction, project: Project, number: int) -> Point:
    """Return an entry of a project that is in use, and lock it."""
    entry = await _of_project(data, project, number)
    if entry is None or entry.state == PointState.OFFERED:
        raise PointRefusedError(f"The memory of the project has no entry {number}.")
    if entry.state != PointState.IN_USE:
        raise PointRefusedError(f"The entry {number} is not in use any more.")
    return entry


async def _offered(data: Transaction, project: Project, number: int) -> Point:
    """Return a point that the coordinator can decide on, and lock it."""
    offer = await _of_project(data, project, number)
    # What a person blocked is not told.
    if offer is None or offer.state == PointState.BLOCKED:
        raise PointRefusedError(f"No thread offers a point {number}.")
    if offer.state != PointState.OFFERED:
        raise PointRefusedError(await _what_was_decided(data, offer))
    if offer.for_person:
        raise PointRefusedError(f"A person decides on point {number}.")
    return offer


async def _of_project(data: Transaction, project: Project, number: int) -> Point | None:
    point = await data.points.lock(number)
    if point is None or point.level != PointLevel.PROJECT:
        return None
    return point if point.project_id == project.id else None


async def _what_was_decided(data: Transaction, point: Point) -> str:
    """The first decision on a point holds. Say what it was and whose."""
    steps = await data.points.changes_of(point.id)
    decided = [one for one in steps if one.what in _DECISIONS]
    text = f"It was decided on point {point.id} already."
    if not decided:
        return text
    last = decided[-1]
    text += f" It {_DECISIONS[last.what]}, by {_BY[last.by]}."
    return f"{text} The reason was: {last.reason}" if last.reason else text


_DECISIONS = {
    PointChange.PUT_TO_USE: "was taken in",
    PointChange.LEFT_OUT: "was left out",
    PointChange.REPLACED: "is out of date",
    PointChange.OUT_OF_DATE: "is out of date",
}
_BY = {
    PointAuthor.AGENT: "an agent",
    PointAuthor.COORDINATOR: "you",
    PointAuthor.PERSON: "a person",
    PointAuthor.SERVER: "the server",
}


def _by(agent: Agent, reason: str) -> Decision:
    return Decision(
        by=PointAuthor.COORDINATOR,
        agent_id=agent.id,
        run_id=agent.run_id,
        reason=reason,
    )


async def news_of_points(data: Transaction, project: Project, run: Run) -> str | None:
    """Write what a run of the console is told of the memory, and keep that it was.

    The same run is told the same again. A later one is told how many offers are open.
    """
    news = await data.points.news_for(project.id, run.id)
    await data.points.tell([one.id for one in news], run.id)
    offers = [one for one in news if one.state == PointState.OFFERED]
    decided = [one for one in news if one.state != PointState.OFFERED]
    known = {one.id for one in offers}
    earlier = sum(
        is_open_offer(one) and one.id not in known
        for one in await data.points.of_project(project.id)
    )
    parts = []
    if offers:
        ids = {one.found_by for one in offers if one.found_by is not None}
        origins = await data.points.origins(ids)
        corrected = {one.id: await _corrected(data, one) for one in offers}
        lines = write_offered(offers, origins, corrected)
        parts.append(_as_many(_OFFERS, lines, _OFFERED))
    if decided:
        parts.append(_as_many(_VERDICTS, write_verdicts(decided), _DECIDED))
    if earlier:
        parts.append(
            f"Points from before that nobody decided on yet: {earlier}. list_points"
            ' lists them with the level "offered".'
        )
    return "\n\n".join(parts) or None


async def _corrected(data: Transaction, offer: Point) -> list[Point]:
    """Return the entry that an offer corrects, and those that took its place since."""
    entries: list[Point] = []
    number = offer.corrects
    # What takes a place is newer, or a person used an older entry again.
    while number is not None and all(one.id != number for one in entries):
        entry = await data.points.one(number)
        if entry is None or entry.project_id != offer.project_id:
            break
        if entry.level != PointLevel.PROJECT:
            break
        # What a person blocked is not told.
        if entry.state == PointState.BLOCKED:
            break
        entries.append(entry)
        number = entry.replaced_by
    return entries


_OFFERS = "These points are offered to the memory of the project:"
_VERDICTS = "You asked a person about these points. The person decided:"


def _as_many(heading: str, lines: list[str], size: int) -> str:
    """Write as many lines as fit into a size, and say how many are missing."""
    text = heading
    for number, line in enumerate(lines):
        if len(text) + len(line) + 1 > size:
            return (
                f"{text}\n{len(lines) - number} more are left out here. list_points and"
                " read_point show them."
            )
        text += f"\n{line}"
    return text


async def entries_of(
    data: Transaction, project: Project, thread_id: UUID
) -> list[Point]:
    """Return the entries in use that came from a thread."""
    entries = await data.points.in_use(project_id=project.id)
    ids = {one.found_by for one in entries if one.found_by is not None}
    origins = await data.points.origins(ids)
    return [
        one
        for one in entries
        if one.found_by in origins and origins[one.found_by].thread_id == thread_id
    ]
