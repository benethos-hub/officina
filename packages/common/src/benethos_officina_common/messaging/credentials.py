"""The request of a worker for the credential of a remote.

The credential travels in the answer alone. No event and no task holds it, so no stream
keeps it.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.event_data import Number
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.texts import (
    CredentialSecret,
    CredentialUser,
    RemoteAddress,
)


class Credential(Message):
    """What signs in at a remote."""

    user: CredentialUser
    secret: CredentialSecret


class AskCredential(Message):
    """A worker asks for the credential of the project whose agent it works for."""

    agent_id: UUID
    turn: Number
    # The remote it is meant for, as the task names it. The project can have another
    # one by now.
    address: RemoteAddress
    # The worker fetches itself before a run begins, or it gives the credential to
    # the agent.
    use: Literal["fetch", "agent"]


class CredentialGiven(Message):
    outcome: Literal["given"] = "given"
    # Missing when the project has none. The remote may be open to everyone.
    credential: Credential | None


CredentialAnswer = Annotated[
    CredentialGiven | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
CREDENTIAL_ANSWER: TypeAdapter[CredentialAnswer] = TypeAdapter(CredentialAnswer)
