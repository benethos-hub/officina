"""What the API for the web interface answers on the memory."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from benethos_officina_common.messaging.memory import (
    AllEvidence,
    Evidence,
    FindingOutcome,
    PointKind,
    PointLine,
    PointNumber,
    PointText,
    Reason,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_common.users import NamedUser

# What the level above did with a point that was handed up to it. An agent takes it in,
# leaves it or did not decide. A run hands the points of its first agent on to its
# thread.
DoneAbove = Literal["taken_in", "left", "undecided", "handed_on"]
# Why the work that an entry of a project speaks of is missing in what new threads start
# from: the result of its thread is not brought in yet, or the thread was given up.
WorkMissing = Literal["not_in", "given_up"]
PointNumbers = Annotated[tuple[PointNumber, ...], Field(max_length=20)]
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
    # The user, when a person did it.
    by_user: NamedUser | None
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
    # What a later agent needs it for. Empty when nobody said it.
    line: str
    reason: str
    evidence: list[Evidence]
    state: PointState
    # Only a finding has one.
    outcome: FindingOutcome | None
    outcome_reason: str
    # The agent that found it. It is missing when a person wrote it, and for a note from
    # before the notes were points. The first step says who wrote it.
    found_by: AgentOfPoint | None
    # The point one level below that it was made from.
    made_from: int | None
    # A point of a level above whose place it takes when it gets there.
    corrects: int | None
    # The point that took its place.
    replaced_by: int | None
    # The points of its level whose place it took, the oldest first.
    took_place_of: list[int]
    # What the level above did with it. It is missing when the point was not handed up:
    # its agent still works, its run has no thread, or the point is a note, a settled
    # finding or not in use.
    above: DoneAbove | None
    # The point that was made from it last, one level above.
    taken_in_as: int | None
    # The following are for a point of a project. A pinned entry comes with every task.
    pinned: bool
    # How many characters it takes of those that the pinned entries may have.
    characters: int | None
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
    # How many characters all pinned entries of the project have. The project says how
    # many they may have.
    pinned_characters: int


class OpenPoint(Point):
    """A point that a person decides on."""

    # The points of the project whose place it takes, unless both hold: entries in use,
    # and an offer that its thread put in its place. When there is none, these are the
    # entries that it speaks of, and it replaces nothing. The state of each tells.
    entries: list[Point]


class PointQuestion(BaseModel):
    """What a person decides on together. No run waits for it.

    That is one point that the coordinator asked about. Or it is all points of a thread,
    in a project where a person decides on every one.
    """

    project_id: UUID
    project: str
    # Missing for what the coordinator marked itself.
    thread_id: UUID | None
    thread: str | None
    # Why the coordinator asks.
    question: str | None
    # The instructions of the project, when the point speaks against them.
    instructions: str | None
    points: list[OpenPoint]
    since: datetime


class PointDecision(BaseModel):
    """What a person decides on a point that was offered to a project."""

    model_config = ConfigDict(extra="forbid")

    answer: Literal["take", "leave"]
    reason: Reason = ""
    # Words, a line and a kind for the entry, in place of those of the point.
    text: PointText | None = None
    line: PointLine | None = None
    kind: PointKind | None = None
    # Without it the entries in use that the question shows are out of date then.
    both_hold: bool = False

    @model_validator(mode="after")
    def _fits(self) -> Self:
        _refuse_note(self.kind)
        given = self.text or self.line or self.kind or self.both_hold
        if self.answer == "leave" and given:
            raise ValueError("a point that is left out takes a reason alone")
        return self


class NewEntry(BaseModel):
    """What a person writes into the memory of a project."""

    model_config = ConfigDict(extra="forbid")

    kind: PointKind
    text: PointText
    # What a later agent needs it for. Without it the first line of the text stands in
    # the directory that comes with a task.
    line: PointLine = ""
    reason: Reason = ""
    evidence: AllEvidence = ()
    pinned: bool = False
    # The entries in use whose place it takes.
    replaces: PointNumbers = ()

    @model_validator(mode="after")
    def _is_no_note(self) -> Self:
        _refuse_note(self.kind)
        return self


class EntryChange(BaseModel):
    """What a person changes in an entry in use. A field that is left out stays."""

    model_config = ConfigDict(extra="forbid")

    kind: PointKind = PointKind.FACT
    text: PointText = "-"
    line: PointLine = ""
    reason: Reason = ""
    evidence: AllEvidence = ()
    pinned: bool = False
    # Why it is changed. The history shows it.
    why: Reason = ""

    @model_validator(mode="after")
    def _is_no_note(self) -> Self:
        _refuse_note(self.kind)
        return self


class NewNote(BaseModel):
    """What a person writes for the later runs of a coordinator."""

    model_config = ConfigDict(extra="forbid")

    text: PointText


class PointReason(BaseModel):
    """Why a person does something with a point. It can be empty."""

    model_config = ConfigDict(extra="forbid")

    reason: Reason = ""


class PointReturn(PointReason):
    """How a point gets to use that is out of date or was left out."""

    # Without it the entries that lose their place to it are out of date then.
    both_hold: bool = False


class Clearing(BaseModel):
    """What a clearing of the archives would remove."""

    points: int
    # In bytes, counted as the size of the archives.
    size: int
    # How many of the points that stay would lose what they were made from.
    lose_original: int
    # Names exactly these points. The clearing takes it back, so that nothing else goes.
    seen: str


class MemoryArchive(BaseModel):
    """What the memory of a project keeps below its entries.

    That is every point of an agent that ended, and the points of closed threads.
    """

    points: int
    # In bytes: the words of the points with their reasons and what they rest on, and
    # what is kept of every step with them, earlier wordings included.
    size: int
    # At how many bytes the archives count as full. That stops nothing.
    limit: int
    full: bool
    # What nothing refers to, from closed threads.
    unreferenced: Clearing
    # That and the originals that only an entry out of use or the memory of a closed
    # thread refers to.
    with_originals: Clearing


class LineOfEntry(BaseModel):
    """An entry in the directory that comes with a task."""

    id: int
    kind: PointKind
    # Only a finding has one.
    outcome: FindingOutcome | None
    # What it is for, or the first line of its text when nobody wrote that.
    line: str


class SubjectOfMemory(BaseModel):
    """One subject of a directory that an agent wrote."""

    name: str
    says: str
    # The numbers of its entries. Empty when it has words.
    entries: list[int]
    # The words that find its entries, and how many they found when it was written.
    words: str | None
    found: int | None


class DirectoryBySubject(BaseModel):
    """The directory of a memory as an agent wrote it last."""

    # As an agent gets it.
    text: str
    subjects: list[SubjectOfMemory]
    written_at: datetime
    # The run that wrote it, with what its agent used.
    run_id: UUID
    model: str
    input_tokens: int
    output_tokens: int


class MemoryDirectory(BaseModel):
    """What an agent that reads the memory of a project gets of its entries now.

    With `by_subject` the lines are those of the entries that came or changed since that
    was written, and `left_out` counts what of these did not fit.
    """

    # In the order in which an agent gets them.
    lines: list[LineOfEntry]
    # How many characters they take, and how many they may take.
    size: int
    most: int
    # How many entries did not fit. An agent is told their number.
    left_out: int
    # How many pinned entries come in full above the lines.
    whole: int
    # Missing while the lines of all entries fit, and before the first one is written.
    by_subject: DirectoryBySubject | None
    # The entries that it names and that are no longer in use.
    out_of_use: list[int]
    # Whether an agent is to write one, or does so now.
    being_written: bool
    # The newest run that was to write one, when it failed or was stopped.
    failed_run_id: UUID | None


class ClearArchive(BaseModel):
    """What a person has removed. It cannot be undone."""

    model_config = ConfigDict(extra="forbid")

    what: Literal["unreferenced", "with_originals"]
    seen: Annotated[str, Field(pattern="^[0-9a-f]{64}$")]


def _refuse_note(kind: PointKind | None) -> None:
    if kind == PointKind.NOTE:
        raise ValueError("an entry of a project is no note")


class PointWithOriginals(Point):
    """One point and what it was made from, down to the first one."""

    # The nearest comes first.
    originals: list[Point]
    # What loses its place when a person takes this point in or uses it again, unless
    # both hold: entries in use, and an offer that its thread put in its place. When
    # there is none, the entries that it speaks of come as they are, and it replaces
    # nothing. The state of each tells.
    entries: list[Point]
