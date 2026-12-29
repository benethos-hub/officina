"""What is stored, as the other layers see it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.descriptions.checks import Check
from agent_xt_common.descriptions.workflows import Workflow
from agent_xt_common.messaging.events import Event, WentOn
from agent_xt_common.messaging.turns import PersonMessage, WorkingCopy
from agent_xt_common.states import AgentState, RunState, ThreadState


@dataclass(frozen=True)
class NewProject:
    """A project that is not stored yet."""

    id: UUID
    name: str
    # The name of the repository that its agents work on.
    repository: str | None = None
    description: str = ""
    # Every agent of the project gets them, behind the instructions of its type.
    instructions: str = ""
    # The branch that its threads start from. Without one that is what is checked
    # out.
    start_branch: str | None = None
    # Whether each of its threads gets a branch with a lasting name.
    lasting_branches: bool = False


@dataclass(frozen=True, kw_only=True)
class Project(NewProject):
    created_at: datetime


@dataclass(frozen=True)
class NewThread:
    """A thread that is not stored yet."""

    id: UUID
    project_id: UUID
    title: str
    # It is unique in its project and part of the name of its branch.
    short: str


@dataclass(frozen=True)
class Thread(NewThread):
    state: ThreadState
    # The run that failed or was stopped, while those behind it wait for a person.
    held_by: UUID | None
    # Its branch with a lasting name, once a run has left work there.
    branch: str | None
    opened_at: datetime

    @property
    def held(self) -> bool:
        return self.held_by is not None


@dataclass(frozen=True, kw_only=True)
class NewRun:
    """A run that is not stored yet."""

    id: UUID
    task: str
    state: RunState
    # The thread that it belongs to and its place there, counted from 1.
    thread_id: UUID | None = None
    place: int | None = None


@dataclass(frozen=True, kw_only=True)
class Run(NewRun):
    # Where it started in the repository of its project.
    start_branch: str | None
    start_commit: str | None
    # The first branch with work that an agent of it finished there.
    branch: str | None
    commit: str | None
    opened_at: datetime
    # The title of its thread, and the project with its name.
    thread: str | None
    project_id: UUID | None
    project: str | None


@dataclass(frozen=True)
class RunOfThread(Run):
    """A run with what a person reads of it in its thread."""

    # The result of its first agent. One that failed or was stopped has none.
    answer: str | None
    # What persons wrote to its agents too late, in the order of the events.
    messages_not_taken: tuple[str, ...]


@dataclass(frozen=True)
class EarlierRun:
    """What a later run of the same thread learns about a run."""

    place: int
    task: str
    state: RunState
    # The result of its first agent. One that failed or was stopped has none.
    answer: str | None
    # The branches of agents that did not finish. No later run starts at them.
    unfinished: tuple[str, ...] = ()


@dataclass(frozen=True)
class NewAgent:
    """An agent that is not stored yet."""

    id: UUID
    run_id: UUID
    parent_id: UUID | None
    type: AgentType
    # The workflow that it leads.
    workflow: Workflow | None
    # What its commands have to pass.
    check: Check | None
    # Where it works. Without one it reads the working directory of a worker.
    working_copy: WorkingCopy | None
    task: str


@dataclass(frozen=True)
class Agent(NewAgent):
    created_at: datetime
    state: AgentState
    # The number of the newest turn and whether it is still going on.
    turn: int
    turn_open: bool
    # The id of the request that began the newest turn.
    turn_request: UUID | None
    # How many turns in a row began and never ended.
    lost_turns: int
    # Why the newest turn began or, between two turns, why the next one will.
    went_on: WentOn | None
    input_tokens: int
    output_tokens: int
    # What it asks the level above, until the answer is there.
    question: str | None
    # The branch with the work that it did in a copy of its own.
    branch: str | None
    # The commands that wait for a person. They are filled in for a reader.
    commands: tuple[StoredCall, ...] = ()
    # What persons wrote to it and it did not take yet. Filled in for a reader too.
    messages: tuple[PersonMessage, ...] = ()


TaskKind = Literal["turn", "close_copy", "remove_reading_copy"]


@dataclass(frozen=True)
class StoredTask:
    """A task for a worker, which always names an agent.

    It asks for the next turn of the agent, to close its working copy, or to remove
    what its run was given to read.
    """

    id: UUID
    kind: TaskKind
    run_id: UUID
    agent_id: UUID
    working_copy: WorkingCopy | None
    # A turn that it began has ended, or none is needed any more.
    ended: bool


@dataclass(frozen=True)
class StoredCall:
    """A call of a tool that waits for something outside the turn."""

    # The agent that waits, the step with the answer of its model, and the id.
    agent_id: UUID
    step: int
    call_id: str
    # The child that it waits for. A question waits for the level above.
    child_id: UUID | None
    # Both are missing until the result is there.
    outcome: str | None
    result: str | None
    # A command that waits for a person, and what the judge said about it.
    command: str | None = None
    reason: str | None = None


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


@dataclass(frozen=True)
class StoredEvent:
    """An event and its place in the order in which the server stored them."""

    position: int
    event: Event
