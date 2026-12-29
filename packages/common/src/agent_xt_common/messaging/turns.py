"""The task for a worker and the requests it makes in a turn.

A turn is one stretch of work of an agent, done by one worker. A step is one
message between the agent and its model. The server stores a step and does
not look inside.

Every request here is safe to repeat. The same request gives the same answer.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.descriptions.checks import Check
from agent_xt_common.descriptions.workflows import Workflow
from agent_xt_common.messages import Message, Refused, TurnOver
from agent_xt_common.messaging.events import (
    BranchStoredData,
    CopyKeptData,
    Count,
    Number,
    WentOn,
)
from agent_xt_common.messaging.tree import CallResults
from agent_xt_common.texts import BoundedText, GivenId

# NATS carries messages of up to 1 MiB. A step travels as base64, which is a
# third longer.
MAX_STEP: Final = 700_000


class WorkingCopy(Message):
    """A clone of a repository in which agents change files.

    It is known by the agent that it was made for. Others can work in it too.
    """

    owner: UUID
    # The owner of the copy that it was made from. Without one it was made from
    # the repository that the worker was started on.
    origin: UUID | None


class Task(Message):
    """The server asks for the next turn of an agent."""

    kind: Literal["turn"] = "turn"
    id: UUID
    run_id: UUID
    agent_id: UUID
    # Where the agent works. Without one it reads the working directory.
    working_copy: WorkingCopy | None


class CloseCopy(Message):
    """The server asks a worker to store the work in a copy and to remove it.

    The agent of the copy is at its end. The task is no turn and asks no model.
    """

    kind: Literal["close_copy"] = "close_copy"
    id: UUID
    run_id: UUID
    working_copy: WorkingCopy


class Step(Message):
    """One message of the conversation. The first one has the number 1."""

    number: Number
    message: Annotated[bytes, Field(min_length=1, max_length=MAX_STEP)]


class BeginTurn(Message):
    """A worker that took a task asks for the turn."""

    # The worker makes a new one for each task it takes.
    id: UUID
    task: Task


class TypeChoice(Message):
    """A type as an agent sees it that chooses one to spawn."""

    name: GivenId
    description: BoundedText


class WorkflowChoice(TypeChoice):
    """A workflow as an agent sees it that chooses one."""

    # The type of the agent that leads it.
    lead: GivenId


class Briefing(Message):
    """The turn began. This is what the worker needs for it."""

    outcome: Literal["begun"] = "begun"
    turn: Number
    # Why the agent goes on. A first turn has no reason.
    went_on: WentOn | None
    type: AgentType
    task: Annotated[BoundedText, Field(min_length=1)]
    # The numbers of the last stored step and event of the agent.
    last_step: Count
    last_seq: Count
    # A task that is not reported as in progress for this many seconds goes
    # to another worker.
    confirm_within: Annotated[float, Field(gt=0)]
    # The most requests to a model in this turn.
    max_requests: Annotated[int, Field(ge=1)]
    # The types that the agent may spawn.
    spawns: tuple[TypeChoice, ...]
    # The workflows that the agent may name when it spawns.
    workflows: tuple[WorkflowChoice, ...]
    # The one that it leads itself.
    workflow: Workflow | None
    # What its commands have to pass.
    check: Check | None
    # The results of the calls that waited last, once all are there.
    results: CallResults | None


class NothingToDo(Message):
    """The task needs no turn any more. The worker drops it."""

    outcome: Literal["nothing"] = "nothing"


class GiveTurnBack(Message):
    """A worker that is stopped ends its turn, so that another goes on.

    The answer is that the turn is over, also when it was so before.
    """

    agent_id: UUID
    # The id of the request that began the turn. The worker can be stopped
    # before it knows the number.
    begun_by: UUID


class CopyClosed(Message):
    """A worker has closed a copy, or has given up to close it."""

    # The id of the task that asked for it.
    task: UUID
    owner: UUID
    # Missing when nothing was changed or the work could not be stored.
    branch: BranchStoredData | None
    # The folder of a copy that could not be closed. It stays where it is.
    kept: CopyKeptData | None


class Noted(Message):
    outcome: Literal["noted"] = "noted"


class AddStep(Message):
    """A worker asks to store the next step of its turn."""

    agent_id: UUID
    turn: Number
    step: Step


class StepStored(Message):
    outcome: Literal["stored"] = "stored"


class ReadSteps(Message):
    """A worker asks for the steps after a number."""

    agent_id: UUID
    after: Count


class StepsPage(Message):
    """Steps in their order, as many as one message holds."""

    outcome: Literal["page"] = "page"
    steps: tuple[Step, ...]


AnyTask = Annotated[Task | CloseCopy, Field(discriminator="kind")]
# What reads a message of the queue.
ANY_TASK: TypeAdapter[AnyTask] = TypeAdapter(AnyTask)

_BY_OUTCOME = Field(discriminator="outcome")
BeginTurnAnswer = Annotated[Briefing | NothingToDo | Refused, _BY_OUTCOME]
GiveTurnBackAnswer = Annotated[TurnOver | Refused, _BY_OUTCOME]
CopyClosedAnswer = Annotated[Noted | Refused, _BY_OUTCOME]
AddStepAnswer = Annotated[StepStored | TurnOver | Refused, _BY_OUTCOME]
ReadStepsAnswer = Annotated[StepsPage | Refused, _BY_OUTCOME]

# What reads the answers to each request.
BEGIN_TURN_ANSWER: TypeAdapter[BeginTurnAnswer] = TypeAdapter(BeginTurnAnswer)
GIVE_TURN_BACK_ANSWER: TypeAdapter[GiveTurnBackAnswer] = TypeAdapter(GiveTurnBackAnswer)
COPY_CLOSED_ANSWER: TypeAdapter[CopyClosedAnswer] = TypeAdapter(CopyClosedAnswer)
ADD_STEP_ANSWER: TypeAdapter[AddStepAnswer] = TypeAdapter(AddStepAnswer)
READ_STEPS_ANSWER: TypeAdapter[ReadStepsAnswer] = TypeAdapter(ReadStepsAnswer)
