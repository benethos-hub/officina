"""Say who has access to a project beside its owner, give it and end it."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.states import ProjectAct
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.errors import (
    AccessRefusedError,
    UnknownProjectError,
)
from benethos_officina_server.domain.projects.owners import hold_own
from benethos_officina_server.domain.rights import access_at
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.users import Member


class ProjectMembers:
    """Who has access to the projects. ``by`` is the user who reads or acts.

    Everybody with access to a project reads who else has it. Its owner alone changes
    it, also while every project is open.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def of(self, project_id: UUID, *, by: UUID) -> list[Member]:
        """Return who has access to a project, or raise ``UnknownProjectError``."""
        async with self._database.transaction() as data:
            project = await data.projects.one(project_id)
            members = await data.project_members.of(project_id)
        if project is None or access_at(by, project.place_for(by)) is None:
            raise UnknownProjectError(str(project_id))
        return members

    async def give(
        self, project_id: UUID, to: UUID, access: Access, *, by: UUID
    ) -> Member:
        """Give a user access to a project, or change the one that the user has.

        Raise ``UnknownProjectError``, ``NotAllowedError``, or ``AccessRefusedError``
        for the owner and for a user who is not there or is switched off.
        """
        async with self._database.transaction() as data:
            # A user is held before a project, as the removal of one does it.
            is_there = await data.users.hold(to)
            await hold_own(data, project_id, by)
            if to == by:
                raise AccessRefusedError("The project belongs to this user.")
            if not is_there:
                raise AccessRefusedError(
                    "There is no such user, or the user is switched off."
                )
            before = await data.project_members.one(project_id, to)
            given = await data.project_members.give(project_id, to, access)
            if given == before:
                return given
            act = ProjectAct.SHARED if before is None else ProjectAct.ACCESS_CHANGED
            await data.project_steps.add(project_id, act, by, access, about_user=to)
        self._live.put(Change("project", project_id=project_id))
        return given

    async def end(self, project_id: UUID, user_id: UUID, *, by: UUID) -> None:
        """End the access of a user, and every live connection of that user.

        Nothing happens for a user who has none. Raise ``UnknownProjectError``, or
        ``NotAllowedError``.
        """
        async with self._database.transaction() as data:
            await hold_own(data, project_id, by)
            if not await data.project_members.end(project_id, user_id):
                return
            await data.project_steps.add(
                project_id, ProjectAct.SHARE_ENDED, by, about_user=user_id
            )
        self._live.put(Change("project", project_id=project_id))
        self._live.end_connections_of(user_id)
