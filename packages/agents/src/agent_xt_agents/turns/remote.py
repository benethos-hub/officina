"""The remote of a project during a turn of an agent."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.shared.signing_in import SignIn
from agent_xt_common.messaging.credentials import AskCredential, CredentialGiven
from agent_xt_common.messaging.tree import NotAllowed


class CredentialServer(Protocol):
    """Where a credential comes from. The connection to the server is one."""

    async def ask_credential(
        self, request: AskCredential
    ) -> CredentialGiven | NotAllowed: ...


class SignIns:
    """Asks for the credential of a remote in one turn of an agent.

    It is kept in memory alone.
    """

    def __init__(self, server: CredentialServer, agent_id: UUID, turn: int) -> None:
        self._server = server
        self._agent_id = agent_id
        self._turn = turn

    async def ask(self, address: str, use: Literal["fetch", "agent"]) -> SignIn | None:
        """Return what signs in at a remote, or ``None`` when the project has nothing.

        Raise ``CopyError`` with the reason of the server when it gives none.
        """
        answer = await self._server.ask_credential(
            AskCredential(
                agent_id=self._agent_id, turn=self._turn, address=address, use=use
            )
        )
        if isinstance(answer, NotAllowed):
            raise CopyError(answer.reason)
        if answer.credential is None:
            return None
        return SignIn(address, answer.credential)
