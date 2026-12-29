"""What an agent asks of the tree it belongs to, and what comes back.

Such a call of a tool has no result in the same turn. The agent waits, and
the results are part of the briefing of its next turn.

A call is known by the agent, the number of the step that holds the answer of
the model, and the id of the call. The same call that is made again has no
further effect.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from agent_xt_common.events import Number
from agent_xt_common.messages import Message, Refused, TurnOver
from agent_xt_common.texts import BoundedText, GivenId


class TreeCall(Message):
    """The fields that every such call has."""

    agent_id: UUID
    turn: Number
    # The step that holds the answer of the model with the call.
    step: Number
    call_id: GivenId


class SpawnAgent(TreeCall):
    """An agent asks for a child that works on a part of its task."""

    type: GivenId
    task: Annotated[BoundedText, Field(min_length=1)]


class Accepted(Message):
    """The call is stored. Its result comes later."""

    outcome: Literal["accepted"] = "accepted"


class NotAllowed(Message):
    """The call has no effect. The reason is meant for the model."""

    outcome: Literal["not_allowed"] = "not_allowed"
    reason: BoundedText


TreeAnswer = Annotated[
    Accepted | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
TREE_ANSWER: TypeAdapter[TreeAnswer] = TypeAdapter(TreeAnswer)

# How the thing ended that a call waited for: a child finished or failed.
CallOutcome = Literal["finished", "failed"]


class CallResult(Message):
    """What came back for a call."""

    call_id: GivenId
    outcome: CallOutcome
    # The child that it comes from.
    agent_id: UUID
    text: BoundedText


class CallResults(Message):
    """The results of all calls of one answer of the model that waited."""

    step: Number
    results: Annotated[tuple[CallResult, ...], Field(min_length=1)]
