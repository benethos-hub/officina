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

from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.event_data import Number
from benethos_officina_common.texts import (
    MAX_WITH_FILES,
    BoundedText,
    GivenId,
    LongText,
)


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
    # The name of the workflow that the child is to lead.
    workflow: GivenId | None
    # An agent of the run that has ended. The copy of the child then begins with the
    # work of that one, and otherwise where the run started.
    begins_from: UUID | None


class Question(Message):
    """Asks the level above, which is the parent of an agent or a person."""

    kind: Literal["question"] = "question"
    text: Annotated[BoundedText, Field(min_length=1)]
    # What the agent did to find the answer itself.
    tried: BoundedText


class Answer(Message):
    """Answers the question of an agent one level below."""

    kind: Literal["answer"] = "answer"
    to: UUID
    text: Annotated[BoundedText, Field(min_length=1)]


AgentMessage = Annotated[Question | Answer, Field(discriminator="kind")]


class SendMessage(TreeCall):
    """An agent writes to another one. What comes back is the result."""

    message: AgentMessage


class AskVerdict(TreeCall):
    """An agent asks whether a command may run that the judge is unsure of.

    A person decides. The agent waits for the verdict.
    """

    command: Annotated[BoundedText, Field(min_length=1)]
    # What the judge said.
    reason: BoundedText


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

# What ended the wait of a call. A child finished, failed or asks a question,
# or a question of the agent itself was answered. A person allowed or refused a
# command.
CallOutcome = Literal["finished", "failed", "asks", "answered", "allowed", "refused"]


class CallResult(Message):
    """What came back for a call."""

    call_id: GivenId
    outcome: CallOutcome
    # The child that it comes from. An answer comes from above and names none.
    agent_id: UUID | None
    # The files that came with an answer of a person stand behind it.
    text: Annotated[LongText, Field(max_length=MAX_WITH_FILES)]
    # The points that a child hands up at its end, in words for the model.
    points: BoundedText | None = None


class CallResults(Message):
    """The results of all calls of one answer of the model that waited."""

    step: Number
    results: Annotated[tuple[CallResult, ...], Field(min_length=1)]
