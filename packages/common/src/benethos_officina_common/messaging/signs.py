"""The sign that a worker sends while the model of an agent answers.

It says that something happens and nothing more. It is a plain message of NATS. No
stream keeps it, and nobody sends it again. The next one takes its place.
"""

from __future__ import annotations

from typing import Final, Literal
from uuid import UUID

from benethos_officina_common.messages import Message
from benethos_officina_common.messaging.events import Count, Number

# Nothing has arrived yet, or the newest part that arrived is thinking, text or the
# call of a tool.
Phase = Literal["waits", "thinks", "writes", "calls"]

# After this many seconds without another sign the last one counts no more. Its
# worker is lost.
SIGN_LASTS: Final = 30
# The longest time between two signs of one request, in seconds.
MAX_SIGN_INTERVAL: Final = 10


class RequestSign(Message):
    """How far the answer to a request of an agent is. It holds none of its text."""

    run_id: UUID
    agent_id: UUID
    turn: Number
    # Missing once the request is over.
    phase: Phase | None
    # Since the request was sent, by the clock of the worker. The clocks of two
    # machines can differ, so no time is sent.
    seconds: Count
    # What the answer has so far. It is an estimate.
    tokens: Count
