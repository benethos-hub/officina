"""The signs that a worker sends: how far an answer is, and that the worker is there.

A sign is a plain message of NATS. No stream keeps it, and nobody sends it again. The
next one takes its place.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import Field

from benethos_officina_common.messages import Message
from benethos_officina_common.messaging.events import Count, Number
from benethos_officina_common.texts import GivenId, RepositoryName

# Nothing has arrived yet, or the newest part that arrived is thinking, text or the
# call of a tool.
Phase = Literal["waits", "thinks", "writes", "calls"]

# After this many seconds without another sign the last one counts no more. Its
# worker is lost.
SIGN_LASTS: Final = 30
# The longest time between two signs of one request, in seconds.
MAX_SIGN_INTERVAL: Final = 10
# The time between two signs that a worker is there, and how long one counts. In
# seconds.
WORKER_SIGN_INTERVAL: Final = 30
WORKER_SIGN_LASTS: Final = 90
# A sign is one message, so its lists have an end.
MAX_LISTED: Final = 1_000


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


class Below(Message):
    """The names of what lies below a folder of a worker."""

    names: Annotated[tuple[RepositoryName, ...], Field(max_length=MAX_LISTED)]
    # Whether these are all of them. Only then a name that is missing is not there.
    whole: bool


class WorkerSign(Message):
    """That a worker is there and what it can do.

    It holds no path, no address, no key and no name of the machine.
    """

    # Made when the worker starts.
    worker_id: UUID
    # The logical names of its models.
    models: Annotated[tuple[GivenId, ...], Field(max_length=MAX_LISTED)]
    searches_web: bool
    runs_commands: bool
    # Whether it has the folder for the files of projects that keep them on a disk.
    reaches_disk: bool
    # Missing when it was started without a folder for them.
    repositories: Below | None
    folders: Below | None
    # The last sign of a worker that stops.
    leaves: bool = False
