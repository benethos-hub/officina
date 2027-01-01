"""What an agent does with the points of its own memory.

It marks a point, words it anew and takes it back. No request changes a point of another
one.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from benethos_officina_common.forms_of_secrets import secret_in
from benethos_officina_common.messaging.memory import (
    ChangePoint,
    FindingOutcome,
    MarkPoint,
    PointKind,
    TakeBackPoint,
    most_characters,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.reach import reach_of
from benethos_officina_server.domain.points.decisions import Decision
from benethos_officina_server.shared.memory import (
    KINDS_IN_USE,
    NewChange,
    NewPoint,
    Point,
)
from benethos_officina_server.shared.records import Agent


@dataclass(frozen=True)
class PointLimits:
    """What the server allows an agent to mark."""

    # The most points that an agent marks in one turn.
    in_a_turn: int = 20
    kinds: Collection[PointKind] = KINDS_IN_USE


async def mark(
    data: Transaction, agent: Agent, asked: MarkPoint, limits: PointLimits
) -> str:
    """Add a point to the memory of an agent, or raise ``PointRefusedError``."""
    # A note is no point for others. It has a tool of its own.
    known = [one for one in limits.kinds if one != PointKind.NOTE]
    if asked.point_kind not in known:
        kinds = ", ".join(known)
        raise PointRefusedError(f"This kind is not in use. Take one of: {kinds}.")
    given = [asked.text, asked.line, asked.reason]
    refuse_secrets([*given, *(one.text for one in asked.evidence)])
    own = await data.points.of_agent(agent.id)
    # What it took in from below does not count.
    marked = [one for one in own if one.turn == agent.turn and one.made_from is None]
    if len(marked) >= limits.in_a_turn:
        raise PointRefusedError(
            f"You marked {limits.in_a_turn} points in this turn, which is the limit."
            " Word one of them anew when it can say more."
        )
    if asked.corrects is not None:
        await _refuse_what_is_not_above(data, agent, asked.corrects)
    run = await data.runs.one(agent.run_id)
    if run is None or run.project_id is None:
        raise PointRefusedError("A run without a project has no memory.")
    finding = asked.point_kind == PointKind.FINDING
    number = await data.points.add(
        NewPoint(
            level=PointLevel.AGENT,
            project_id=run.project_id,
            thread_id=run.thread_id,
            agent_id=agent.id,
            turn=agent.turn,
            kind=asked.point_kind,
            text=asked.text,
            line=asked.line,
            reason=asked.reason,
            evidence=asked.evidence,
            outcome=FindingOutcome.OPEN if finding else None,
            found_by=agent.id,
            corrects=asked.corrects,
        )
    )
    await data.points.note(change_by(agent, number, PointChange.MARKED, "", {}))
    return f"Point {number} is marked."


async def change(data: Transaction, agent: Agent, asked: ChangePoint) -> str:
    """Word a point of an agent anew. The words from before stay stored."""
    point = await own_point(data, agent.id, asked.point)
    given = {
        "text": asked.text,
        "line": asked.line,
        "reason": asked.reason,
        "evidence": asked.evidence,
    }
    fields = {
        name: value
        for name, value in given.items()
        if value is not None and value != getattr(point, name)
    }
    if not fields:
        raise PointRefusedError(f"Nothing would change in point {point.id}.")
    if asked.text is not None:
        refuse_long_text(point.kind, asked.text)
    refuse_secrets(
        [
            asked.text or "",
            asked.line or "",
            asked.reason or "",
            *(one.text for one in asked.evidence or ()),
        ]
    )
    before = {name: getattr(point, name) for name in fields}
    done = change_by(agent, point.id, PointChange.REWORDED, "", before)
    await data.points.change(done, fields)
    return f"Point {point.id} is changed."


async def take_back(data: Transaction, agent: Agent, asked: TakeBackPoint) -> str:
    """Take a point of an agent back. It stays stored and counts no more."""
    point = await own_point(data, agent.id, asked.point)
    refuse_secrets([asked.reason])
    before = {"state": point.state}
    done = change_by(agent, point.id, PointChange.TAKEN_BACK, asked.reason, before)
    await data.points.change(done, {"state": PointState.TAKEN_BACK})
    return f"Point {point.id} is taken back."


def refuse_long_text(kind: PointKind, text: str) -> None:
    if len(text) > most_characters(kind):
        what = "note" if kind == PointKind.NOTE else "point"
        raise PointRefusedError(
            f"A {what} has at most {most_characters(kind)} characters."
        )


def refuse_secrets(texts: Iterable[str]) -> None:
    """Refuse texts that seem to hold a secret. The answer does not repeat it."""
    for text in texts:
        if (found := secret_in(text)) is not None:
            raise PointRefusedError(
                f"The text seems to hold {found}. The memory keeps no secret. Say"
                " where it is kept instead."
            )


async def own_point(data: Transaction, agent_id: UUID, number: int) -> Point:
    """Return a point of an agent that is in use, and lock it."""
    point = await data.points.lock(number)
    if point is None or point.agent_id != agent_id:
        # It does not say whether another one has it.
        raise PointRefusedError(f"You have no point {number} in your own memory.")
    if point.state != PointState.IN_USE:
        raise PointRefusedError(f"Point {number} is not in use any more.")
    return point


async def _refuse_what_is_not_above(
    data: Transaction, agent: Agent, number: int
) -> None:
    reach = await reach_of(data, agent)
    point = await data.points.one(number)
    if point is None or point.state != PointState.IN_USE or not reach.is_above(point):
        raise PointRefusedError(
            f"You read no point {number} above you, so you cannot correct it."
        )


def change_by(
    agent: Agent,
    number: int,
    what: PointChange,
    reason: str,
    before: dict[str, Any],
    decision: UUID | None = None,
) -> NewChange:
    """Say what an agent did with a point. A decision can hold several changes."""
    done = Decision(
        by=PointAuthor.AGENT,
        agent_id=agent.id,
        run_id=agent.run_id,
        reason=reason,
        id=decision or uuid4(),
    )
    return done.step(number, what, before)
