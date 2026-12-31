"""The requests for the credential of the remote of a project."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.messaging.credentials import Credential
from benethos_officina_common.projects import NewCredential, Project
from benethos_officina_server.domain.projects.credentials import (
    CredentialRefusedError,
    Credentials,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.web.answers import project_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.projects import UNKNOWN_PROJECT, unknown_project


def add_credential_routes(app: FastAPI, credentials: Credentials) -> None:
    """Add the requests that set and remove a credential. None reads one."""

    @app.put(
        "/api/projects/{project_id}/credential",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT
        | {409: {"description": "No credential can be stored for the project"}},
    )
    async def set_credential(project_id: UUID, new: NewCredential, by: By) -> Project:
        """Store the credential for the remote. No request returns it."""
        credential = Credential(user=new.user, secret=new.secret)
        try:
            return project_sent(await credentials.keep(project_id, credential, by=by))
        except UnknownProjectError:
            raise unknown_project() from None
        except CredentialRefusedError as error:
            raise HTTPException(409, str(error)) from None

    @app.delete(
        "/api/projects/{project_id}/credential",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT,
    )
    async def remove_credential(project_id: UUID, by: By) -> Project:
        """Forget the credential. A project that has none stays as it is."""
        try:
            return project_sent(await credentials.remove(project_id, by=by))
        except UnknownProjectError:
            raise unknown_project() from None
