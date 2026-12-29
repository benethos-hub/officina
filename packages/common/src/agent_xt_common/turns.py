"""The task for a worker and the requests it makes in a turn.

A turn is one stretch of work of an agent, done by one worker. A step is one
message between the agent and its model. The server stores a step and does
not look inside.

Every request here is safe to repeat. The same request gives the same answer.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from agent_xt_common.events import ContractError, Count, Number
from agent_xt_common.texts import BoundedText, Name

# NATS carries messages of up to 1 MiB. A step travels as base64, which is a
# third longer.
MAX_STEP: Final = 700_000


class _Message(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        ser_json_bytes="base64",
        val_json_bytes="base64",
        hide_input_in_errors=True,
    )


class Task(_Message):
    """The server asks for the next turn of an agent."""

    id: UUID
    run_id: UUID
    agent_id: UUID


class Step(_Message):
    """One message of the conversation. The first one has the number 1."""

    number: Number
    message: Annotated[bytes, Field(min_length=1, max_length=MAX_STEP)]


class BeginTurn(_Message):
    """A worker that took a task asks for the turn."""

    # The worker makes a new one for each task it takes.
    id: UUID
    task: Task


class Briefing(_Message):
    """The turn began. This is what the worker needs for it."""

    outcome: Literal["begun"] = "begun"
    turn: Number
    # Why the agent goes on. A first turn has no reason.
    went_on: Literal["worker_lost", "results"] | None
    agent: Name
    model: Name
    task: Annotated[BoundedText, Field(min_length=1)]
    # The numbers of the last stored step and event of the agent.
    last_step: Count
    last_seq: Count
    # A task that is not reported as in progress for this many seconds goes
    # to another worker.
    confirm_within: Annotated[float, Field(gt=0)]


class NothingToDo(_Message):
    """The task needs no turn any more. The worker drops it."""

    outcome: Literal["nothing"] = "nothing"


class AddStep(_Message):
    """A worker asks to store the next step of its turn."""

    agent_id: UUID
    turn: Number
    step: Step


class StepStored(_Message):
    outcome: Literal["stored"] = "stored"


class TurnOver(_Message):
    """The turn is not the newest one or has ended. The worker lets go of it."""

    outcome: Literal["over"] = "over"


class ReadSteps(_Message):
    """A worker asks for the steps after a number."""

    agent_id: UUID
    after: Count


class StepsPage(_Message):
    """Steps in their order, as many as one message holds."""

    outcome: Literal["page"] = "page"
    steps: tuple[Step, ...]


class Refused(_Message):
    """The server could not do what a request asked."""

    outcome: Literal["refused"] = "refused"
    reason: BoundedText


_BY_OUTCOME = Field(discriminator="outcome")
BeginTurnAnswer = Annotated[Briefing | NothingToDo | Refused, _BY_OUTCOME]
AddStepAnswer = Annotated[StepStored | TurnOver | Refused, _BY_OUTCOME]
ReadStepsAnswer = Annotated[StepsPage | Refused, _BY_OUTCOME]

# What reads the answers to each request.
BEGIN_TURN_ANSWER: TypeAdapter[BeginTurnAnswer] = TypeAdapter(BeginTurnAnswer)
ADD_STEP_ANSWER: TypeAdapter[AddStepAnswer] = TypeAdapter(AddStepAnswer)
READ_STEPS_ANSWER: TypeAdapter[ReadStepsAnswer] = TypeAdapter(ReadStepsAnswer)


def to_bytes(message: BaseModel) -> bytes:
    """Return a task, a request or an answer as the bytes of a message."""
    return message.model_dump_json().encode()


def from_bytes[Kind: BaseModel](kind: type[Kind], message: bytes) -> Kind:
    """Return the task or request a message holds, or raise ``ContractError``."""
    try:
        return kind.model_validate_json(message)
    except ValidationError:
        raise ContractError(f"the message is no {kind.__name__}") from None


def answer_from_bytes[Answer](form: TypeAdapter[Answer], message: bytes) -> Answer:
    """Return the answer a message holds, or raise ``ContractError``."""
    try:
        return form.validate_json(message)
    except ValidationError:
        raise ContractError("the message is no answer to the request") from None
