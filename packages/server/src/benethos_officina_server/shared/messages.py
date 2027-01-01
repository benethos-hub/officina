"""What persons write to the agents, as it is stored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from benethos_officina_common.messaging.turns import PersonMessage
from benethos_officina_server.shared.users import Named

MessageOutcome = Literal["taken", "returned"]


@dataclass(frozen=True)
class WaitingMessage:
    """What a person wrote to an agent that did not take it yet, and the user."""

    message: PersonMessage
    by_user: Named | None


@dataclass(frozen=True)
class MessageOfRun:
    """What a person wrote to an agent of a run, and the user."""

    run_id: UUID
    text: str
    time: datetime
    # Missing while it waits. Then the agent took it, or came to its end before.
    outcome: MessageOutcome | None
    by_user: Named | None
