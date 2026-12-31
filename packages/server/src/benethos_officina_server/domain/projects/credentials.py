"""Keep the credentials for the remotes and hand them to the workers."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messages import (
    ContractError,
    TurnOver,
    from_bytes,
    to_bytes,
)
from benethos_officina_common.messaging.credentials import (
    AskCredential,
    Credential,
    CredentialGiven,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import ProjectAct
from benethos_officina_server.data.sealing import (
    KeyFileError,
    Seal,
    SealError,
    read_seal,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.records import Project

# The layers above take these from here and not from the data.
__all__ = [
    "CredentialRefusedError",
    "Credentials",
    "KeyFileError",
    "Seal",
    "read_seal",
]


class CredentialRefusedError(Exception):
    """A credential cannot be stored. The text says why to a person."""


class Credentials:
    """The credential of each project. Without a seal the server stores none.

    ``by`` is the user who sets or removes one.
    """

    def __init__(self, database: Database, live: Live, seal: Seal | None) -> None:
        self._database = database
        self._live = live
        self._seal = seal

    async def keep(
        self, project_id: UUID, credential: Credential, *, by: UUID | None = None
    ) -> Project:
        """Store the credential for the remote of a project, in place of an older one.

        Raise ``UnknownProjectError`` or ``CredentialRefusedError``.
        """
        if self._seal is None:
            raise CredentialRefusedError(
                "The server has no key to encrypt a credential with."
            )
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            if project.remote is None:
                raise CredentialRefusedError("The project names no remote.")
            text = to_bytes(credential).decode()
            sealed = self._seal.close(text, _purpose(project_id, project.remote))
            await data.credentials.keep(project_id, sealed, by)
            await data.project_steps.add(project_id, ProjectAct.CREDENTIAL_SET, by)
        return await self._changed(project_id)

    async def remove(self, project_id: UUID, *, by: UUID | None = None) -> Project:
        """Forget the credential of a project, or raise ``UnknownProjectError``."""
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            if project.has_credential:
                await data.credentials.remove(project_id)
                await data.project_steps.add(
                    project_id, ProjectAct.CREDENTIAL_REMOVED, by
                )
        return await self._changed(project_id)

    async def _changed(self, project_id: UUID) -> Project:
        async with self._database.transaction() as data:
            project = await data.projects.one(project_id)
        if project is None:
            raise UnknownProjectError(str(project_id))
        self._live.put(Change("project", project_id=project_id))
        return project

    async def ask(
        self, request: AskCredential
    ) -> CredentialGiven | NotAllowed | TurnOver:
        """Give a credential to the worker that has the turn of an agent.

        It is the one of the project of that agent and no other. For the agent itself
        it is given only when its type works with the remote.
        """
        async with self._database.transaction() as data:
            agent = await data.agents.lock(request.agent_id)
            if agent is None or request.turn != agent.turn or not agent.turn_open:
                return TurnOver()
            project = await data.projects.of_run(agent.run_id)
            if project is None or project.remote != request.address:
                return NotAllowed(reason="The project has no such remote any more.")
            if request.use == "agent" and not agent.type.remote:
                return NotAllowed(
                    reason=f"The type {agent.type.name} does not work with the remote."
                )
            sealed = await data.credentials.of_project(project.id)
        if sealed is None:
            return CredentialGiven(credential=None)
        credential = self._opened(sealed, _purpose(project.id, request.address))
        if credential is None:
            return NotAllowed(
                reason="The server cannot read the credential for the remote. A person"
                " has to enter it again."
            )
        return CredentialGiven(credential=credential)

    def _opened(self, sealed: bytes, purpose: str) -> Credential | None:
        """Return a credential, or ``None`` when the key is missing or another one."""
        if self._seal is None:
            return None
        try:
            return from_bytes(Credential, self._seal.open(sealed, purpose).encode())
        except (SealError, ContractError):
            return None


def _purpose(project_id: UUID, address: str) -> str:
    """Bind a credential to its project and to the address that it was given for."""
    return f"{project_id} {address}"
