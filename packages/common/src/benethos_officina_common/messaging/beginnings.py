"""What an agent begins with anew when its history was compacted."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.console import ConsoleBriefing
from benethos_officina_common.messaging.events import Count, Number
from benethos_officina_common.messaging.turns import PersonMessages
from benethos_officina_common.texts import MAX_NAMES, BoundedText, GivenId, LongText


class BeginAnew(Message):
    """A worker asks what an agent begins with now, to compact its history."""

    agent_id: UUID
    turn: Number


class AnsweredQuestion(Message):
    """What an agent asked the level above, and what that said."""

    call_id: GivenId
    question: BoundedText
    answer: BoundedText


class NewBeginning(Message):
    """What stands in a briefing before the first step, as it is now.

    It also holds what stays word for word of the history: what persons wrote to the
    agent, and the answers from the level above.
    """

    outcome: Literal["new_beginning"] = "new_beginning"
    today: Annotated[BoundedText, Field(min_length=1)]
    from_memory: Annotated[LongText, Field(min_length=1)] | None
    console: ConsoleBriefing | None
    # Only those that a step holds, the oldest first.
    messages: PersonMessages
    answers: Annotated[tuple[AnsweredQuestion, ...], Field(max_length=MAX_NAMES)]
    # How many older ones of the two there are that did not fit.
    left_out: Count
    # The points of the agent itself, the newest first and each with its first line, and
    # the numbers of those that stand there.
    own_points: Annotated[BoundedText, Field(min_length=1)] | None = None
    numbers: Annotated[tuple[Number, ...], Field(max_length=MAX_NAMES)] = ()
    # Those of the agents below it on which it did not decide.
    undecided: Annotated[BoundedText, Field(min_length=1)] | None = None


BeginAnewAnswer = Annotated[
    NewBeginning | TurnOver | Refused, Field(discriminator="outcome")
]
# What reads the answer.
BEGIN_ANEW_ANSWER: TypeAdapter[BeginAnewAnswer] = TypeAdapter(BeginAnewAnswer)
