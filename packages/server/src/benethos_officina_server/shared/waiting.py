"""What waits for a person, as the other layers see it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.states import (
    HeldFor,
    ResultReason,
    ResultState,
    RunState,
    ThreadKind,
)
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
    place: int
    thread_id: UUID
    thread: str
    # Missing for a chat.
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


@dataclass(frozen=True, kw_only=True)
class WaitingResult:
    """The result of a closed thread that did not arrive where its project wants it.

    Somebody has to ask for it once more.
    """

    thread_id: UUID
    thread: str
    project_id: UUID
    project: str
    result_state: ResultState
    # Why it did not arrive, and what the agent said about it.
    reason: ResultReason | None
    said: str | None
    # Where it goes when somebody asks again. Without one that is the branch that
    # threads start from.
    git_server: GitServer | None
    # When somebody took it, or asked for it the last time.
    since: datetime
