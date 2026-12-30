"""What waits for a person, as the other layers see it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.states import HeldFor, RunState, ThreadKind
from benethos_officina_server.shared.records import StoredCall


@dataclass(frozen=True)
class WaitingForPerson:
    """A question or a command on which a person has to decide.

    One of the two is there.
    """

    agent_id: UUID
    # The name of its type.
    agent: str
    question: str | None
    command: StoredCall | None
    # When the agent began to wait.
    since: datetime
    run_id: UUID
    # The task of the run.
    task: str
    # These are missing for a run without a thread.
    place: int | None
    thread_id: UUID | None
    thread: str | None
    project_id: UUID | None
    project: str | None


@dataclass(frozen=True, kw_only=True)
class HeldLine:
    """The line of a thread that is held while runs wait in it.

    No agent of it waits. Somebody has to let the line go on.
    """

    thread_id: UUID
    thread: str
    # It can be the console of its project.
    kind: ThreadKind
    project_id: UUID
    project: str
    # The run behind which the others wait, and why.
    held_by: UUID
    place: int
    state: RunState
    held_for: HeldFor
    # How many runs wait in the line, and since when the first of them is held up.
    in_line: int
    since: datetime
