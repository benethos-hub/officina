"""The coordinator decides on what threads offer to the memory of its project."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messaging.console import MemoryMode
from benethos_officina_common.messaging.memory import (
    AskAboutPoint,
    FindingOutcome,
    LeavePoints,
    ListUndecided,
    MarkOutOfDate,
    TakeInPoint,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.decided import (
    last_reasons,
    what_was_decided,
)
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.own import refuse_long_text, refuse_secrets
from benethos_officina_server.domain.memory.reading import is_open_offer
from benethos_officina_server.domain.memory.wording import (
    as_many,
    how_many_fit,
    write_offered,
    write_undecided,
    write_verdicts,
)
from benethos_officina_server.domain.points.decisions import (
    Decision,
    lose_place,
    put_to_use,
    set_fields,
)
from benethos_officina_server.domain.points.lines import cut_line, with_reason
from benethos_officina_server.domain.points.offering import (
    entries_corrected,
    touched_entry,
)
from benethos_officina_server.shared.memory import Point
from benethos_officina_server.shared.records import Agent, Project, Run

OfferRequest = TakeInPoint | LeavePoints | MarkOutOfDate | AskAboutPoint | ListUndecided

# The most characters of the offered points that come with a run, of what a person
# decided and of the findings that are over.
_OFFERED = 8_000
_DECIDED = 3_000
_OVER = 3_000
_ONE_THAT_IS_OVER = 1_000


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
        case AskAboutPoint():
            return await _ask(data, project, agent, asked)


async def _take_in(
    data: Transaction, project: Project, agent: Agent, asked: TakeInPoint
) -> str:
    offer = await _offered(data, project, asked.point)
    if asked.text is not None:
        refuse_long_text(offer.kind, asked.text)
    refuse_secrets([asked.text or "", asked.line or "", asked.reason])
    touched = await touched_entry(data, offer)
    replaced = {} if touched is None else {touched.id: touched}
    if asked.replaces is not None:
        entry = await entry_in_use(data, project, asked.replaces)
        replaced[entry.id] = entry
    decision = _by(agent, asked.reason)
    await put_to_use(
        data,
        decision,
        offer,
        text=asked.text,
        line=asked.line,
        replaces=list(replaced.values()),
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
    if project.memory == MemoryMode.MANUAL:
        raise PointRefusedError(
            "In this project a person decides what the memory holds. Tell the person."
        )
    refuse_secrets([asked.reason])
    entry = await entry_in_use(data, project, asked.point)
    await lose_place(data, _by(agent, asked.reason), entry)
    return f"Point {entry.id} is out of date. No agent reads it any more."


async def _ask(
    data: Transaction, project: Project, agent: Agent, asked: AskAboutPoint
) -> str:
    """Leave the decision to a person. Neither the agent nor its line waits for it."""
    refuse_secrets([asked.text])
    offer = await _offered(data, project, asked.point)
    if asked.against is not None:
        await entry_in_use(data, project, asked.against)
    new = {
        "for_person": True,
        "question": asked.text,
        "against": asked.against,
        "against_instructions": asked.against_instructions,
    }
    decision = _by(agent, asked.text)
    await set_fields(data, decision, offer, PointChange.ASKED, **new)
    return f"A person decides on point {offer.id}. Go on. A later run is told of it."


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
        raise PointRefusedError(await what_was_decided(data, offer, to_person=False))
    if offer.for_person:
        raise PointRefusedError(f"A person decides on point {number}.")
    return offer


async def _of_project(data: Transaction, project: Project, number: int) -> Point | None:
    point = await data.points.lock(number)
    if point is None or point.level != PointLevel.PROJECT:
        return None
    return point if point.project_id == project.id else None


def _by(agent: Agent, reason: str) -> Decision:
    return Decision(
        by=PointAuthor.COORDINATOR,
        agent_id=agent.id,
        run_id=agent.run_id,
        reason=reason,
    )


async def news_of_points(data: Transaction, project: Project, run: Run) -> str | None:
    """Write what a run of the console is told of the memory, and keep that it was.

    That happens when the run begins. When it begins once more, it is told the same
    again. A later one is told how many offers are open. What a person decided comes
    with a later run when it does not fit, since no tool lists it.
    """
    news = await data.points.news_for(project.id, run.id)
    offers = [one for one in news if one.state == PointState.OFFERED]
    decided = [one for one in news if one.state != PointState.OFFERED]
    verdicts = write_verdicts(decided, await last_reasons(data, decided))
    fits = how_many_fit(_VERDICTS, verdicts, _DECIDED)
    told = [one.id for one in (*offers, *decided[:fits])]
    await data.points.tell(told, run.id)
    await data.points.tell([one.id for one in decided[fits:]], None)
    known = {one.id for one in offers}
    earlier = sum(
        is_open_offer(one) and one.id not in known
        for one in await data.points.of_project(project.id)
    )
    parts = []
    if offers:
        ids = {one.found_by for one in offers if one.found_by is not None}
        origins = await data.points.origins(ids)
        corrected = {one.id: await entries_corrected(data, one) for one in offers}
        lines = write_offered(offers, origins, corrected)
        parts.append(as_many(_OFFERS, lines, _OFFERED, _READ_THEM))
    if decided:
        parts.append(as_many(_VERDICTS, verdicts, _DECIDED, _LATER))
    if earlier:
        parts.append(
            f"Points from before that nobody decided on yet: {earlier}. list_points"
            ' lists them with the level "offered".'
        )
    if over := await _findings_over(data, project):
        parts.append(over)
    return "\n\n".join(parts) or None


async def _findings_over(data: Transaction, project: Project) -> str | None:
    """Name the entries that call a finding open which its thread is done with.

    An agent of a thread changes no entry of the project. So each run of the console is
    told, until somebody acts.
    """
    of_findings = [
        (one.made_from, one)
        for one in await data.points.in_use(project_id=project.id)
        if one.outcome == FindingOutcome.OPEN and one.made_from is not None
    ]
    originals = await data.points.numbered({number for number, _ in of_findings})
    done = {one.id for one in originals if one.outcome in _DONE_WITH}
    lines = [
        cut_line(with_reason(one), _ONE_THAT_IS_OVER)
        for number, one in reversed(of_findings)
        if number in done
    ]
    if not lines:
        return None
    asks = _TELL if project.memory == MemoryMode.MANUAL else _MARK
    return as_many(f"{_FINDINGS_OVER} {asks}", lines, _OVER, _LATER_ON)


_DONE_WITH = (FindingOutcome.SETTLED, FindingOutcome.DROPPED)
_FINDINGS_OVER = "These findings were settled or dropped in their thread since."
_MARK = "Mark an entry as out of date when it does not hold any more:"
_TELL = "Tell the person:"
_LATER_ON = "They come with a later run, once these are out of date."


_OFFERS = "These points are offered to the memory of the project:"
_READ_THEM = "list_points and read_point show them."
_LATER = "They come with your next run."
_VERDICTS = "You asked a person about these points. This became of them:"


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
