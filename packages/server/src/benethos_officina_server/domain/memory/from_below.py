"""What an agent does with the points of the agents that it spawned.

A child hands its points up when it ends. The agent takes one in, leaves it, or says
what became of a finding. The point of the child stays as it was. The first agent of a
run also says what became of a finding that an earlier run left to the thread.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from benethos_officina_common.messaging.memory import (
    FindingOutcome,
    LeavePoints,
    PointKind,
    SetOutcome,
    TakeInPoint,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.own import (
    change_by,
    own_point,
    refuse_long_text,
    refuse_secrets,
)
from benethos_officina_server.domain.memory.reach import reach_of
from benethos_officina_server.domain.points.decisions import Decision, set_fields
from benethos_officina_server.domain.points.handing_on import goes_up, withdraw
from benethos_officina_server.domain.runs.states import is_at_end
from benethos_officina_server.shared.memory import NewPoint, Point
from benethos_officina_server.shared.records import Agent


async def handed_up(data: Transaction, child_id: UUID) -> list[Point]:
    """Return the points that an agent hands up at its end, the oldest first."""
    points = await data.points.in_use([child_id])
    return [one for one in reversed(points) if goes_up(one)]


async def undecided(data: Transaction, agent: Agent) -> list[Point]:
    """Return the points of its children that an agent did not decide on, by age."""
    children = [
        one
        for one in await data.agents.of_run(agent.run_id)
        if one.parent_id == agent.id and is_at_end(one)
    ]
    points = [one for child in children for one in await handed_up(data, child.id)]
    decided = await data.points.decided_by(agent.id, [one.id for one in points])
    return sorted(
        (one for one in points if one.id not in decided), key=lambda one: one.id
    )


async def take_in(data: Transaction, agent: Agent, asked: TakeInPoint) -> str:
    """Make a point of a child an entry of the own memory."""
    point = await _handed(data, agent, asked.point)
    if (mine := await _entry_of(data, agent, point.id)) is not None:
        raise PointRefusedError(f"You took point {point.id} in as point {mine.id}.")
    number = await _add(data, agent, point, asked)
    return f"Point {point.id} is taken in. In your memory it is point {number}."


async def leave(data: Transaction, agent: Agent, asked: LeavePoints) -> str:
    """Leave points where they are. Either all of them are left or none."""
    refuse_secrets([asked.reason])
    numbers = dict.fromkeys(asked.points)
    for number in numbers:
        await _handed(data, agent, number)
        if (mine := await _entry_of(data, agent, number)) is not None:
            raise PointRefusedError(
                f"You took point {number} in as point {mine.id}. Take that one back"
                " instead. Nothing was left."
            )
    decision = uuid4()
    for number in numbers:
        left = change_by(agent, number, PointChange.LEFT, asked.reason, {}, decision)
        await data.points.note(left)
    return "They stay in the archive, and nothing is lost."


async def set_outcome(data: Transaction, agent: Agent, asked: SetOutcome) -> str:
    """Say what became of a finding.

    One of a child is taken in with it, when nothing did so before. One of the thread
    changes where it lies, and an open offer of it to the project is taken back.
    """
    if asked.outcome == FindingOutcome.DROPPED and not asked.reason.strip():
        raise PointRefusedError("Say why the finding is dropped.")
    refuse_secrets([asked.reason])
    entry = await _finding_of_thread(data, agent, asked.point)
    entry = entry or await _finding(data, agent, asked.point)
    decision = Decision(
        by=PointAuthor.AGENT,
        agent_id=agent.id,
        run_id=agent.run_id,
        reason=asked.reason,
    )
    fields = {"outcome": asked.outcome, "outcome_reason": asked.reason}
    await set_fields(data, decision, entry, PointChange.OUTCOME_SET, **fields)
    if entry.level == PointLevel.THREAD and asked.outcome != FindingOutcome.OPEN:
        await withdraw(data, decision, entry)
    return f"Point {entry.id} is {asked.outcome.value}."


async def _finding_of_thread(
    data: Transaction, agent: Agent, number: int
) -> Point | None:
    """Return a finding that an earlier run left to the thread of a first agent."""
    if agent.parent_id is not None:
        return None
    point = await data.points.one(number)
    reach = await reach_of(data, agent)
    if point is None or point.level != PointLevel.THREAD or not reach.is_above(point):
        return None
    if point.state != PointState.IN_USE:
        raise PointRefusedError(f"Point {number} is not in use any more.")
    if point.kind != PointKind.FINDING:
        raise PointRefusedError(f"Point {number} is no finding.")
    # The run holds its thread, so nobody else changes the point.
    return await data.points.lock(number)


async def _finding(data: Transaction, agent: Agent, number: int) -> Point:
    """Return the entry for a finding, which the agent can name by either number."""
    point = await data.points.one(number)
    if point is not None and point.agent_id == agent.id:
        entry = await own_point(data, agent.id, number)
        if entry.kind == PointKind.FINDING and entry.made_from is None:
            raise PointRefusedError(
                f"You made the finding {number} yourself. Whoever gets it says what"
                " became of it."
            )
    else:
        handed = await _handed(data, agent, number)
        known = await _entry_of(data, agent, number)
        if known is None and handed.kind == PointKind.FINDING:
            plain = TakeInPoint(point=number, text=None, reason="", replaces=None)
            known = await data.points.one(await _add(data, agent, handed, plain))
        entry = known or handed
    if entry.kind != PointKind.FINDING:
        raise PointRefusedError(f"Point {number} is no finding.")
    return entry


async def _handed(data: Transaction, agent: Agent, number: int) -> Point:
    """Return a point that a child handed up."""
    point = await data.points.lock(number)
    children = (await reach_of(data, agent)).children
    if (
        point is None
        or point.level != PointLevel.AGENT
        or point.agent_id is None
        or point.agent_id not in children
        or point.state != PointState.IN_USE
    ):
        # It does not say whether another one has it.
        raise PointRefusedError(f"No agent below you hands you a point {number}.")
    if point.kind == PointKind.NOTE:
        raise PointRefusedError(f"Point {number} is a note. It stays with its agent.")
    child = await data.agents.one(point.agent_id)
    if child is None or not is_at_end(child):
        raise PointRefusedError(
            f"The agent of point {number} still works. It hands its points to you when"
            " it ends."
        )
    return point


async def _entry_of(data: Transaction, agent: Agent, number: int) -> Point | None:
    """Return the point in use that the agent made from one of a child."""
    made = await data.points.made_from([number])
    mine = (
        one
        for one in made
        if one.agent_id == agent.id and one.state == PointState.IN_USE
    )
    return next(mine, None)


async def _add(
    data: Transaction, agent: Agent, point: Point, asked: TakeInPoint
) -> int:
    """Add an entry for a point of a child, and take out what it corrects."""
    text = point.text if asked.text is None else asked.text
    refuse_long_text(point.kind, text)
    line = point.line if asked.line is None else asked.line
    refuse_secrets([text, line, asked.reason])
    replaced = set[int]()
    if asked.replaces is not None:
        replaced.add((await own_point(data, agent.id, asked.replaces)).id)
    corrected = None
    if point.corrects is not None:
        corrected = await data.points.lock(point.corrects)
    gets_there = corrected is not None and corrected.agent_id == agent.id
    if corrected is not None and gets_there and corrected.state == PointState.IN_USE:
        replaced.add(corrected.id)
    number = await data.points.add(
        NewPoint(
            level=PointLevel.AGENT,
            project_id=point.project_id,
            thread_id=point.thread_id,
            agent_id=agent.id,
            turn=agent.turn,
            kind=point.kind,
            text=text,
            line=line,
            reason=point.reason,
            evidence=point.evidence,
            outcome=point.outcome,
            outcome_reason=point.outcome_reason,
            found_by=point.found_by,
            made_from=point.id,
            # What it corrects at a level further up it still corrects there.
            corrects=None if gets_there else point.corrects,
        )
    )
    decision = uuid4()
    for one in (point.id, number):
        taken = change_by(agent, one, PointChange.TAKEN_IN, asked.reason, {}, decision)
        await data.points.note(taken)
    for old in sorted(replaced):
        before = {"state": PointState.IN_USE, "replaced_by": None}
        gone = change_by(agent, old, PointChange.REPLACED, "", before, decision)
        await data.points.change(
            gone, {"state": PointState.OUT_OF_DATE, "replaced_by": number}
        )
    return number
