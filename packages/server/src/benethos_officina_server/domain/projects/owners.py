"""Give a project to another user, who owns it from then on."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.states import ProjectAct
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.rights import NotAllowedError, may_hand_over
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.projects import Project


class NoNextOwnerError(Exception):
    """The user who is to get a project is not there, or is switched off."""


class Owners:
    """Who owns the projects. ``by`` is the user who acts."""

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def hand_over(self, project_id: UUID, to: UUID, *, by: UUID) -> Project:
        """Give a project to another user. One in the archive goes too.

        Nothing happens when the user owns it already. Raise ``UnknownProjectError``,
        ``NoNextOwnerError``, or ``NotAllowedError`` when ``by`` is not the owner.
        """
        async with self._database.transaction() as data:
            # A user is held before a project, as the removal of one does it.
            is_there = await data.users.hold(to)
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            if not may_hand_over(by, project.owner_id):
                raise NotAllowedError
            if not is_there:
                raise NoNextOwnerError
            if to == project.owner_id:
                return project
            await give(data, project_id, to, by=by)
            given = await data.projects.one(project_id)
        if given is None:  # pragma: no cover
            raise UnknownProjectError(str(project_id))
        self._live.put(Change("project", project_id=project_id))
        return given


async def give(data: Transaction, project_id: UUID, to: UUID, *, by: UUID) -> None:
    """Let a user own a project, which is held. The user is held too."""
    # The owner before gave it for the own account at the Git server.
    await data.credentials.remove(project_id)
    await data.projects.change(project_id, {"owner_id": to})
    await data.project_steps.add(project_id, ProjectAct.HANDED_OVER, by, about_user=to)
