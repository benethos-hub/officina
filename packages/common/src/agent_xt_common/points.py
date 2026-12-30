"""What the API for the web interface answers on the memory."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from agent_xt_common.messaging.memory import Evidence, FindingOutcome, PointKind
from agent_xt_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)

# What the level above did with a point that was handed up to it. An agent takes it in,
# leaves it or did not decide. A run hands the points of its first agent on to its
# thread.
DoneAbove = Literal["taken_in", "left", "undecided", "handed_on"]


class AgentOfPoint(BaseModel):
    """An agent that found a point or did something with it."""

    id: UUID
    type: str
    run_id: UUID
    # The place of the run in its thread. A run can belong to no thread.
    place: int | None
    thread: str | None


class PointStep(BaseModel):
    """One thing that was done with a point."""

    # What was done together has the same decision.
    decision: UUID
    what: PointChange
    by: PointAuthor
    agent: AgentOfPoint | None
    run_id: UUID | None
    reason: str
    # The words of the point before, when they were changed.
    words_before: str | None
    time: datetime


class Point(BaseModel):
    """A point of the memory with everything that was done with it."""

    id: int
    level: PointLevel
    project_id: UUID | None
    thread_id: UUID | None
    # Whose it is, when it is a point of an agent.
    agent: AgentOfPoint | None
    kind: PointKind
    text: str
    reason: str
    evidence: list[Evidence]
    state: PointState
    # Only a finding has one.
    outcome: FindingOutcome | None
    outcome_reason: str
    # The agent that found it. It is missing when a person wrote it.
    found_by: AgentOfPoint | None
    # The point one level below that it was made from.
    made_from: int | None
    # A point of a level above whose place it takes when it gets there.
    corrects: int | None
    # The point that took its place.
    replaced_by: int | None
    # What the level above did with it. It is missing when the point was not handed up:
    # its agent still works, its run has no thread, or the point is a note, a settled
    # finding or not in use.
    above: DoneAbove | None
    # The point that was made from it last, one level above.
    taken_in_as: int | None
    created_at: datetime
    # The first one says how it came to its level.
    steps: list[PointStep]


class PointWithOriginals(Point):
    """One point and what it was made from, down to the first one."""

    # The nearest comes first.
    originals: list[Point]
