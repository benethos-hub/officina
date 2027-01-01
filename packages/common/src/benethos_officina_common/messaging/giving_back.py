"""The request of a worker that is stopped in the middle of a turn."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.event_data import Count


class GiveTurnBack(Message):
    """A worker that is stopped ends its turn, so that another goes on.

    The answer is that the turn is over, also when it was so before, or that the server
    has not read every event of the turn yet.
    """

    agent_id: UUID
    # The id of the request that began the turn. The worker can be stopped
    # before it knows the number.
    begun_by: UUID
    # The number of the last event that the worker reported. Without it the turn is over
    # at once, and the server drops the events that it reads later.
    last_seq: Count | None = None


class EventsOnTheWay(Message):
    """The turn is still open, since not every event of it is read. Ask again."""

    outcome: Literal["on_the_way"] = "on_the_way"


GiveTurnBackAnswer = Annotated[
    TurnOver | EventsOnTheWay | Refused, Field(discriminator="outcome")
]
GIVE_TURN_BACK_ANSWER: TypeAdapter[GiveTurnBackAnswer] = TypeAdapter(GiveTurnBackAnswer)
