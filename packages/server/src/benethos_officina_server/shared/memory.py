"""The points of the memory, as they are stored."""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime
from typing import Any
from uuid import UUID

from benethos_officina_common.messaging.memory import (
    Evidence,
    FindingOutcome,
    PointKind,
)
from benethos_officina_common.points import WorkMissing
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.shared.users import Named

# The kinds that an agent marks unless the settings say otherwise. A note has a request
# of its own. A question that stays open is a kind that can be switched on.
KINDS_IN_USE = tuple(
    one for one in PointKind if one not in (PointKind.NOTE, PointKind.QUESTION)
)


@dataclass(frozen=True, kw_only=True)
class NewPoint:
    """A point that is not stored yet."""

    level: PointLevel
    # Whose it is. A point of a thread names no agent, and one of a project names
    # neither. A run without a project has points of agents alone.
    project_id: UUID | None
    thread_id: UUID | None = None
    agent_id: UUID | None = None
    # The turn in which its agent marked it.
    turn: int | None = None
    kind: PointKind
    text: str
    # What a later agent needs it for. Empty when nobody said it, and for a note.
    line: str = ""
    # Why it matters.
    reason: str = ""
    evidence: tuple[Evidence, ...] = ()
    state: PointState = PointState.IN_USE
    # Only a finding has one.
    outcome: FindingOutcome | None = None
    outcome_reason: str = ""
    # The agent that found it. A person who wrote it is no agent.
    found_by: UUID | None = None
    # The point one level below that it was made from.
    made_from: int | None = None
    # A point of a level above whose place it takes when it gets there.
    corrects: int | None = None


# What a point does not take along to a level above.
_OF_ONE_LEVEL = (
    "level",
    "project_id",
    "thread_id",
    "agent_id",
    "turn",
    "state",
    "made_from",
    "corrects",
)


@dataclass(frozen=True, kw_only=True)
class Point(NewPoint):
    id: int
    created_at: datetime
    # Only an entry of a project that is in use can be pinned.
    pinned: bool
    # The entry that took its place.
    replaced_by: int | None
    # Whether what it was made from was removed when the archives were cleared.
    original_removed: bool
    # Whether a person has to decide on it, what the coordinator says about that, and
    # what the point speaks against.
    for_person: bool
    question: str | None
    against: int | None
    against_instructions: bool
    # The run of the console that was told of it last.
    told_in: UUID | None

    @property
    def is_note(self) -> bool:
        """Say whether the coordinator of a project keeps it for its later runs.

        Nobody but the coordinator and a person reads such a point.
        """
        return self.level == PointLevel.THREAD and self.kind == PointKind.NOTE

    def raised(
        self, level: PointLevel, project_id: UUID | None, **other: Any
    ) -> NewPoint:
        """Return the point as a level above gets it.

        It keeps what it says. ``other`` holds what is its own at that level, such as
        the thread or a text in other words.
        """
        says: dict[str, Any] = {
            one.name: getattr(self, one.name)
            for one in fields(NewPoint)
            if one.name not in _OF_ONE_LEVEL
        }
        return NewPoint(
            level=level, project_id=project_id, made_from=self.id, **says | other
        )


@dataclass(frozen=True, kw_only=True)
class Origin:
    """An agent that had to do with a point, and its run.

    A run can belong to no thread.
    """

    id: UUID
    # The name of its type.
    agent: str
    run_id: UUID
    place: int | None
    thread_id: UUID | None
    thread: str | None
    # Whether the work of its thread is missing in what new threads start from.
    work_missing: WorkMissing | None = None


@dataclass(frozen=True, kw_only=True)
class PointInArchives:
    """What a clearing has to know of a point of a project."""

    id: int
    level: PointLevel
    kind: PointKind
    state: PointState
    made_from: int | None
    # In bytes, with everything that was done with it.
    size: int
    # Whether it lies in the archives, and whether nothing goes on there any more.
    archived: bool
    at_rest: bool


@dataclass(frozen=True, kw_only=True)
class SubjectOfMemory:
    """A subject of a directory. It names its entries, or words that find them."""

    name: str
    says: str
    entries: tuple[int, ...]
    words: str | None
    # How many entries the words found when it was written.
    found: int | None

    @property
    def written(self) -> str:
        """The subject as an agent gets it."""
        if self.words is not None:
            counted = "1 entry" if self.found == 1 else f"{self.found} entries"
            where = f'search_memory with "{self.words}" finds {counted}.'
        else:
            word = "Entry" if len(self.entries) == 1 else "Entries"
            where = f"{word} {', '.join(map(str, self.entries))}."
        return f"- {self.name}: {self.says} {where}"


@dataclass(frozen=True, kw_only=True)
class WrittenDirectory:
    """The directory of a memory by subject, as an agent wrote it last."""

    text: str
    subjects: tuple[SubjectOfMemory, ...]
    # The number of the newest change of an entry that its agent was told of.
    reaches_to: int
    run_id: UUID
    written_at: datetime


@dataclass(frozen=True, kw_only=True)
class NewChange:
    """What somebody did with a point, not stored yet."""

    point_id: int
    # What was done together has the same one. An undo takes all of it back.
    decision: UUID
    what: PointChange
    by: PointAuthor
    # The user, when a person did it.
    by_id: UUID | None = None
    agent_id: UUID | None = None
    run_id: UUID | None = None
    reason: str = ""
    # The fields of the point that it changed, as they were before.
    before: dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class Change(NewChange):
    position: int
    time: datetime
    by_user: Named | None = None
