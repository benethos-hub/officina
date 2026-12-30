"""Offer points to the memory of a project.

A thread does so when it comes to rest, and a run of the console with what its
coordinator marked itself.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import takewhile
from uuid import UUID

from agent_xt_common.messaging.console import Mode
from agent_xt_common.messaging.memory import FindingOutcome
from agent_xt_common.states import PointAuthor, PointChange, PointLevel, PointState
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.points.decisions import Decision, block, put_to_use
from agent_xt_server.shared.memory import NewPoint, Point
from agent_xt_server.shared.records import Project, Run, Thread


async def offer(data: Transaction, project: Project, thread: Thread, run: Run) -> bool:
    """Offer the points of a thread that were not offered yet. Return if there are any.

    ``run`` is the one behind which the thread rests. The project is locked.
    """
    of_thread = await data.points.of_thread(thread.id)
    made = await data.points.made_from([one.id for one in of_thread])
    entries = [one for one in made if one.level == PointLevel.PROJECT]
    offered = {one.made_from for one in entries}
    new = [
        _Offer(point, await _touched(data, point, of_thread, entries))
        for point in of_thread
        if point.state == PointState.IN_USE
        and point.id not in offered
        # It was no fault. That matters in its thread alone.
        and point.outcome != FindingOutcome.DROPPED
    ]
    server = Decision(by=PointAuthor.SERVER, run_id=run.id)
    blocked = await _blocked(data, project)
    for one in await _entered(data, project, new, server):
        what = PointChange.OFFERED
        await data.points.note(server.step(one.id, what))
        await _block_the_same(data, blocked, one, server)
    return bool(new)


async def enter_own(
    data: Transaction,
    project: Project,
    run: Run,
    own: Sequence[Point],
    *,
    in_use: bool,
) -> None:
    """Enter what the coordinator marked itself, at the end of its run.

    It decides on the memory anyway, unless a person decides on every point. Without
    ``in_use`` the points are only offered. The run failed, was stopped or folded the
    conversation then, so somebody looks at them first. The same holds for a point that
    corrects an entry whose place another one took meanwhile. Nobody saw these two
    together.
    """
    new = [_Offer(point, point.corrects) for point in own]
    server = Decision(by=PointAuthor.SERVER, run_id=run.id)
    blocked = await _blocked(data, project)
    for one in await _entered(data, project, new, server):
        for number in (one.made_from, one.id):
            if number is not None:
                step = server.step(number, PointChange.HANDED_ON)
                await data.points.note(step)
        if await _block_the_same(data, blocked, one, server):
            continue
        if (
            in_use
            and project.memory != Mode.MANUAL
            and not await _meets_another(data, project, one)
        ):
            coordinator = Decision(
                by=PointAuthor.COORDINATOR, agent_id=one.found_by, run_id=run.id
            )
            replaced = await touched_entry(data, one)
            replaces = [] if replaced is None else [replaced]
            await put_to_use(data, coordinator, one, replaces=replaces)


async def _meets_another(data: Transaction, project: Project, own: Point) -> bool:
    """Say whether another entry in use took the place of the one that it corrects."""
    if own.corrects is None:
        return False
    line = await standing_for(data, own.corrects, project.id)
    return len(line) > 1 and line[-1].state == PointState.IN_USE


async def hand_over(data: Transaction, project_id: UUID, *, to_person: bool) -> None:
    """Give the open offers of a project to a person, or to its coordinator.

    A person keeps what the coordinator asked about, and what came back when a decision
    was undone. The project is locked.
    """
    offers = [
        one
        for one in await data.points.of_project(project_id)
        if one.state == PointState.OFFERED
        and one.question is None
        and one.for_person != to_person
    ]
    numbers = {one.id for one in offers}
    if not to_person:
        steps = await data.points.changes_of(*numbers)
        numbers -= {one.point_id for one in steps if one.what == PointChange.UNDONE}
    await data.points.give(numbers, to_person=to_person)


async def touched_entry(data: Transaction, offered: Point) -> Point | None:
    """Return the entry in use whose place an offered point takes, and lock it."""
    if offered.corrects is None:
        return None
    entry = await data.points.lock(offered.corrects)
    if entry is None or entry.level != PointLevel.PROJECT:
        return None
    same = entry.project_id == offered.project_id
    return entry if same and entry.state == PointState.IN_USE else None


async def standing_for(
    data: Transaction, entry_id: int, project_id: UUID
) -> list[Point]:
    """Return an entry of a project and those that took its place one after the other.

    The last one stands for it now. Nothing comes back when there is no such entry.
    """
    entries: list[Point] = []
    number: int | None = entry_id
    # A person can use an older entry again, so the way can lead back.
    while number is not None and all(one.id != number for one in entries):
        entry = await data.points.one(number)
        if entry is None or entry.level != PointLevel.PROJECT:
            break
        if entry.project_id != project_id:
            break
        entries.append(entry)
        number = entry.replaced_by
    return entries


async def entries_corrected(data: Transaction, offer: Point) -> list[Point]:
    """Return the entry that an offer corrects, and those that took its place since."""
    if offer.corrects is None or offer.project_id is None:
        return []
    entries = await standing_for(data, offer.corrects, offer.project_id)
    # What a person blocked is not told.
    return list(takewhile(lambda one: one.state != PointState.BLOCKED, entries))


async def entries_to_replace(data: Transaction, offered: Point) -> list[Point]:
    """Return the entries whose place a point would take now, by a person's word.

    It goes from the entry that the point corrects, and from the one that the
    coordinator named, to the one in use that stands for each. When none is in use any
    more, the named ones come back as they are.
    """
    if offered.project_id is None:
        return []
    named = {one for one in (offered.corrects, offered.against) if one is not None}
    lines = [await standing_for(data, one, offered.project_id) for one in sorted(named)]
    in_use = {
        line[-1].id: line[-1]
        for line in lines
        if line and line[-1].state == PointState.IN_USE
    }
    return list(in_use.values()) or [line[0] for line in lines if line]


async def entries_that_go(data: Transaction, point: Point) -> list[Point]:
    """Return the entries whose place a point takes when a person puts it to use.

    That is one that was offered, left out or out of date. For every other one nothing
    comes back.
    """
    if point.level != PointLevel.PROJECT or point.project_id is None:
        return []
    if point.state in (PointState.OFFERED, PointState.LEFT_OUT):
        return await entries_to_replace(data, point)
    if point.state != PointState.OUT_OF_DATE:
        return []
    line = await standing_for(data, point.id, point.project_id)
    return [one for one in line[-1:] if one.state == PointState.IN_USE]


@dataclass(frozen=True)
class _Offer:
    """A point that is to be entered, and the entry whose place it takes."""

    point: Point
    touches: int | None


async def _entered(
    data: Transaction, project: Project, new: Collection[_Offer], server: Decision
) -> list[Point]:
    """Store points at the level of the project. Nobody decided on them yet."""
    entered = []
    for one in new:
        point = one.point
        number = await data.points.add(
            NewPoint(
                level=PointLevel.PROJECT,
                project_id=project.id,
                kind=point.kind,
                text=point.text,
                reason=point.reason,
                evidence=point.evidence,
                state=PointState.OFFERED,
                outcome=point.outcome,
                outcome_reason=point.outcome_reason,
                found_by=point.found_by,
                made_from=point.id,
                corrects=one.touches,
            ),
            for_person=project.memory == Mode.MANUAL,
        )
        stored = await data.points.lock(number)
        entered += [] if stored is None else [stored]
    return entered


async def _touched(
    data: Transaction, point: Point, of_thread: Sequence[Point], entries: list[Point]
) -> int | None:
    """Return the entry that a point of a thread touches.

    The point corrects it. Or an earlier point of the thread, whose place this one took,
    became that entry or corrects it. The nearest one counts. The entry can be out of
    use meanwhile. One that nobody used is none.
    """
    for one in await _line_of(data, point, of_thread):
        made = [entry for entry in entries if entry.made_from == one.id]
        for entry in reversed(made):
            if await _was_in_use(data, entry):
                return entry.id
        if one.corrects is not None:
            corrected = await data.points.one(one.corrects)
            if corrected is not None and corrected.level == PointLevel.PROJECT:
                return corrected.id
    return None


async def _line_of(
    data: Transaction, point: Point, of_thread: Sequence[Point]
) -> list[Point]:
    """Return a point of a thread and the earlier ones that it follows, by age.

    It took their place, maybe over several steps. Or it was marked to correct one that
    lost its place in the project before it got to the thread.
    """
    line, wanted = [point], {point.id}
    corrected = await _corrected_below(data, point)
    # A point takes the place of an older one, so the newest are looked at first.
    for one in reversed(of_thread):
        if one.id in wanted:
            continue
        if one.replaced_by in wanted or one.id in corrected:
            line.append(one)
            wanted.add(one.id)
            corrected |= await _corrected_below(data, one)
    return line


async def _corrected_below(data: Transaction, point: Point) -> set[int]:
    """Return what a point of a thread corrected when its agent marked it."""
    below = None if point.made_from is None else await data.points.one(point.made_from)
    return set() if below is None or below.corrects is None else {below.corrects}


async def _was_in_use(data: Transaction, entry: Point) -> bool:
    if entry.state != PointState.OUT_OF_DATE:
        return entry.state == PointState.IN_USE
    steps = await data.points.changes_of(entry.id)
    return any(one.what == PointChange.PUT_TO_USE for one in steps)


async def _blocked(data: Transaction, project: Project) -> dict[str, int]:
    """Return the words that are blocked in a project, each with its oldest point."""
    points = await data.points.of_project(project.id)
    blocked = [one for one in points if one.state == PointState.BLOCKED]
    return {_words(one.text): one.id for one in reversed(blocked)}


async def _block_the_same(
    data: Transaction, blocked: Mapping[str, int], offered: Point, server: Decision
) -> bool:
    """Block a point that says word for word what a person blocked."""
    same = blocked.get(_words(offered.text))
    if same is None:
        return False
    why = f"Point {same} says the same and is blocked."
    # It can be taken back without the others that were offered with it.
    decision = Decision(by=server.by, run_id=server.run_id, reason=why)
    await block(data, decision, offered)
    return True


def _words(text: str) -> str:
    """Spaces, line breaks and capital letters make no difference."""
    return " ".join(text.casefold().split())
