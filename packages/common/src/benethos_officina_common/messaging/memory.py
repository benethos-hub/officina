"""The points that agents keep, and what a worker asks of the memory.

A point is a record with a kind and a limit. It lies at one level: with an agent, with a
thread or with a project. An agent writes at its own level alone, and the server decides
by its place in the tree and by its type what it reads.

The server answers at once, so no such call ends a turn. A call that is made again gets
the answer of the first one and does nothing a second time.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import BeforeValidator, Field

from benethos_officina_common.messages import Message
from benethos_officina_common.messaging.tree import TreeCall
from benethos_officina_common.texts import MAX_NAME, BoundedText, Name

# In characters.
MAX_POINT: Final = 600
MAX_NOTE: Final = 8_000
# What the coordinator of a project keeps in use for its later runs, and how many
# characters all of it has.
MAX_NOTES: Final = 30
MAX_ALL_NOTES: Final = 60_000
MAX_REASON: Final = 400
# The line that says what a point is for.
MAX_LINE: Final = 120
# What a point rests on: so many pieces, each with the length of a name.
MAX_EVIDENCE: Final = 5
MAX_POINTS_AT_ONCE: Final = 20
# The directory of a project by subject: how many subjects it has, how long the name and
# the sentence of one are, and how many entries or words one names.
MAX_SUBJECTS: Final = 40
MAX_SUBJECT: Final = 60
MAX_SAYS: Final = 200
MAX_ENTRIES: Final = 30
MAX_WORDS: Final = 5


class PointKind(StrEnum):
    DECISION = "decision"
    FACT = "fact"
    CONVENTION = "convention"
    WARNING = "warning"
    QUESTION = "question"
    # Something is wrong or missing. It has an outcome.
    FINDING = "finding"
    # What the coordinator of a project writes for its later runs. It lies at the level
    # of the console and is offered to nobody.
    NOTE = "note"


# What an agent marks for the others. A note has a request of its own.
MarkedKind = Literal[
    PointKind.DECISION,
    PointKind.FACT,
    PointKind.CONVENTION,
    PointKind.WARNING,
    PointKind.QUESTION,
    PointKind.FINDING,
]


class FindingOutcome(StrEnum):
    """What became of a finding. The one who got it says so."""

    OPEN = "open"
    SETTLED = "settled"
    # It was no fault, or it stays as it is.
    DROPPED = "dropped"


class Evidence(Message):
    """One thing that a point rests on."""

    sort: Literal["file", "commit", "run", "words"]
    # The path of the file, the commit, the run, or what somebody said.
    text: Annotated[Name, Field(min_length=1)]


# The number of a point. It is unique at the server.
PointNumber = Annotated[int, Field(ge=1, le=2**63 - 1)]
PointNumbers = Annotated[
    tuple[PointNumber, ...], Field(min_length=1, max_length=MAX_POINTS_AT_ONCE)
]
PointText = Annotated[BoundedText, Field(min_length=1, max_length=MAX_NOTE)]
Reason = Annotated[BoundedText, Field(max_length=MAX_REASON)]
# It stands in the directory that an agent gets with its task. Empty when there is none.
PointLine = Annotated[Name, Field(max_length=MAX_LINE, pattern=r"^[^\r\n]*$")]
GivenReason = Annotated[Reason, Field(min_length=1)]
AllEvidence = Annotated[tuple[Evidence, ...], Field(max_length=MAX_EVIDENCE)]


def most_characters(kind: PointKind) -> int:
    """Return how long the text of a point may be."""
    return MAX_NOTE if kind == PointKind.NOTE else MAX_POINT


class MarkPoint(Message):
    """Adds a point to the memory of the agent."""

    kind: Literal["mark_point"] = "mark_point"
    point_kind: PointKind
    text: Annotated[BoundedText, Field(min_length=1, max_length=MAX_POINT)]
    # Why it matters.
    reason: Reason
    evidence: AllEvidence
    # A point of a level above that is wrong. It loses its place when this one gets to
    # its level.
    corrects: PointNumber | None
    # What a later agent needs the point for. A worker from before sends none.
    line: PointLine = ""


class WriteNote(Message):
    """The coordinator of a project writes a note for its later runs."""

    kind: Literal["write_note"] = "write_note"
    text: PointText


class ChangePoint(Message):
    """Words a point of the agent anew, or a note. What is missing stays as it is."""

    kind: Literal["change_point"] = "change_point"
    point: PointNumber
    text: PointText | None
    reason: Reason | None
    evidence: AllEvidence | None
    # A note has none.
    line: PointLine | None = None


class TakeBackPoint(Message):
    """Takes a point of the agent back, or a note. It stays stored."""

    kind: Literal["take_back_point"] = "take_back_point"
    point: PointNumber
    reason: Reason


class SearchMemory(Message):
    """Looks for words in what the agent may read."""

    kind: Literal["search_memory"] = "search_memory"
    words: Annotated[Name, Field(min_length=1, max_length=MAX_NAME)]


class ListPoints(Message):
    """Asks for the points of one level, the newest first."""

    kind: Literal["list_points"] = "list_points"
    # "tree" stands for the agents between this one and the first one of the run.
    # A coordinator alone reads what threads offer to its project, as "offered".
    level: Literal["own", "tree", "thread", "project", "offered"]
    point_kind: PointKind | None
    # Goes on behind this point of the list before.
    after: PointNumber | None


class ReadPoint(Message):
    """Asks for one point whole. A reference leads from it to the one below."""

    kind: Literal["read_point"] = "read_point"
    point: PointNumber


class ReadChild(Message):
    """Asks for the points of an agent that this one spawned."""

    kind: Literal["read_child"] = "read_child"
    child: UUID
    after: PointNumber | None


class TakeInPoint(Message):
    """Takes a point from the level below into the own one, or into the project."""

    kind: Literal["take_in_point"] = "take_in_point"
    point: PointNumber
    # A shorter wording. Without one the words stay.
    text: PointText | None
    reason: Reason
    # The entry that it replaces.
    replaces: PointNumber | None
    # Without one the line of the point stays, also with other words.
    line: PointLine | None = None


class LeavePoints(Message):
    """Leaves points from the level below where they are."""

    kind: Literal["leave_points"] = "leave_points"
    points: PointNumbers
    reason: GivenReason


class SetOutcome(Message):
    """Says what became of a finding from the level below.

    It stands at the entry of the one who took the finding in. One that was not taken in
    yet is taken in with it.
    """

    kind: Literal["set_outcome"] = "set_outcome"
    point: PointNumber
    outcome: FindingOutcome
    reason: Reason


class ListUndecided(Message):
    """The worker asks which points from the level below nobody decided on yet.

    No model calls it. The worker reminds an agent of them before it ends. The answer is
    empty when there are none.
    """

    kind: Literal["list_undecided"] = "list_undecided"


class MarkOutOfDate(Message):
    """The coordinator says that an entry of the project does not hold any more."""

    kind: Literal["mark_out_of_date"] = "mark_out_of_date"
    point: PointNumber
    reason: GivenReason


class AskAboutPoint(Message):
    """The coordinator leaves the decision on an offered point to a person."""

    kind: Literal["ask_about_point"] = "ask_about_point"
    point: PointNumber
    # Why it is unsure.
    text: GivenReason
    # What the point speaks against: an entry, the instructions, or neither.
    against: PointNumber | None
    against_instructions: bool


class Subject(Message):
    """One subject of the directory. It names its entries, or words that find them."""

    name: Annotated[
        Name, Field(description=f"The subject, in at most {MAX_SUBJECT} characters.")
    ]
    says: Annotated[
        BoundedText,
        Field(
            description="What its entries hold, in one sentence of at most"
            f" {MAX_SAYS} characters."
        ),
    ]
    # A model can give a list, which is no tuple.
    entries: Annotated[
        tuple[PointNumber, ...],
        # One that gives words can say so with a null here.
        BeforeValidator(lambda given: () if given is None else given),
        Field(
            strict=False,
            description=f"The numbers of its entries, at most {MAX_ENTRIES}. Leave it"
            " out when you give words.",
        ),
    ] = ()
    words: Annotated[
        Name | None,
        Field(
            description=f"At most {MAX_WORDS} words with which search_memory finds its"
            " entries. Leave it out when you give numbers."
        ),
    ] = None


class WriteDirectory(Message):
    """The agent that sorts the entries of a project gives the directory by subject.

    The server holds the limits, so that the agent hears which one it passed.
    """

    kind: Literal["write_directory"] = "write_directory"
    subjects: tuple[Subject, ...]


MemoryRequest = Annotated[
    MarkPoint
    | WriteNote
    | ChangePoint
    | TakeBackPoint
    | SearchMemory
    | ListPoints
    | ReadPoint
    | ReadChild
    | TakeInPoint
    | LeavePoints
    | SetOutcome
    | ListUndecided
    | MarkOutOfDate
    | AskAboutPoint
    | WriteDirectory,
    Field(discriminator="kind"),
]


class AskMemory(TreeCall):
    """An agent asks something of the memory. ``ConsoleAnswer`` is the form of what
    comes back.
    """

    request: MemoryRequest
