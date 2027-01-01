"""What waits for a person, as the other layers see it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal
from uuid import UUID

from benethos_officina_common.messaging.pauses import PauseReason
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
class PausedForPerson:
    """An agent that is paused until somebody puts the reason in order."""

    agent_id: UUID
    # The name of its type.
    agent: str
    pause_reason: PauseReason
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


# The coordinator checked the result, and nobody took it yet.
TO_CONFIRM: Final = "to_confirm"


@dataclass(frozen=True, kw_only=True)
class WaitingResult:
    """The result of a thread on which a person decides.

    The coordinator checked it, and the person confirms it. Or somebody took it, and it
    did not arrive where its project wants it.
    """

    thread_id: UUID
    thread: str
    project_id: UUID
    project: str
    result_state: ResultState | Literal["to_confirm"]
    # Why it did not arrive, and what the agent said about it.
    reason: ResultReason | None
    said: str | None
    # The run of the console in which the coordinator found it right.
    checked_in: UUID | None
    # Whether work goes somewhere when a person takes it or asks for it again. Without a
    # Git server that is the branch that threads start from.
    moves_work: bool
    git_server: GitServer | None
    # When it was checked, or when somebody took it or asked for it the last time.
    since: datetime
