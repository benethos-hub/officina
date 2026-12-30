"""What the API for the web interface answers on the memory."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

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
# Why the work that an entry of a project speaks of is missing in what new threads start
# from: the result of its thread is not brought in yet, or the thread was given up.
WorkMissing = Literal["not_in", "given_up"]
PointsInPage = Annotated[int, Field(ge=1, le=100)]


class AgentOfPoint(BaseModel):
    """An agent that found a point or did something with it."""

    id: UUID
    type: str
    run_id: UUID
    # The place of the run in its thread. A run can belong to no thread.
    place: int | None
    thread_id: UUID | None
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
    # The following are for a point of a project. A pinned entry comes with every task.
    pinned: bool
    work_missing: WorkMissing | None
    # Whether a person decides on it. The coordinator can say why it asks, and what the
    # point speaks against: an entry, or the instructions of the project.
    for_person: bool
    question: str | None
    against: int | None
    against_instructions: bool
    # Whether what it was made from is gone, since the archives were cleared.
    original_removed: bool
    created_at: datetime
    # The first one says how it came to its level.
    steps: list[PointStep]


class PointsByState(BaseModel):
    in_use: int
    # Nobody decided on these yet.
    offered: int
    out_of_date: int
    left_out: int
    blocked: int


class PointsByKind(BaseModel):
    decision: int
    fact: int
    convention: int
    warning: int
    question: int
    finding: int


class PointPage(BaseModel):
    """Some of the points of a project, the newest first."""

    points: list[Point]
    # Whether older ones follow. The number of the last one here asks for them.
    older: bool
    # Each group counts under the other filters that were given, and not its own.
    by_state: PointsByState
    by_kind: PointsByKind


class PointWithOriginals(Point):
    """One point and what it was made from, down to the first one."""

    # The nearest comes first.
    originals: list[Point]
