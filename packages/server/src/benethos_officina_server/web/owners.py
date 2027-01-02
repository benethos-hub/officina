"""The request that gives a project to another user."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI, HTTPException

from benethos_officina_common.projects import NextOwner, Project
from benethos_officina_server.domain.projects.owners import NoNextOwnerError, Owners
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.web.answers import project_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import (
    UNKNOWN_PROJECT,
    refuse_gone,
    unknown_project,
)


def add_owner_routes(app: FastAPI, owners: Owners) -> None:
    @app.put(
        "/api/projects/{project_id}/owner",
        responses=UNKNOWN_PROJECT
        | {
            403: {"description": "Only the owner does this"},
            409: {"description": "The next owner is not active"},
        },
    )
    async def hand_project_over(project_id: UUID, to: NextOwner, by: By) -> Project:
        """Give the own project to another user. The credential for its remote goes.

        The owner before can still write in it. A program with a token does not do this.
        """
        try:
            with refuse_gone():
                given = await owners.hand_over(project_id, to.user_id, by=by)
            return project_sent(given, by)
        except UnknownProjectError:
            raise unknown_project() from None
        except NotAllowedError:
            raise HTTPException(
                403, "Only the owner of a project hands it over."
            ) from None
        except NoNextOwnerError:
            raise HTTPException(
                409, "There is no such user, or the user is switched off."
            ) from None
