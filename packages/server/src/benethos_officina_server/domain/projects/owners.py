"""Give a project to another user, who owns it from then on."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.states import ProjectAct
from benethos_officina_common.texts import MAX_PLAIN_NAME
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.rights import (
    NotAllowedError,
    UserGoneError,
    access_at,
    is_owner,
)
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

        The owner before can still read it, until the next one ends that. ``give`` says
        when it gets another name. Nothing happens when the user owns it already. Raise
        ``UnknownProjectError``, ``NoNextOwnerError``, ``NotAllowedError`` when ``by``
        is not the owner, or ``UserGoneError``.
        """
        async with self._database.transaction() as data:
            # A user is held before a project, as the removal of one does it.
            is_there = await data.users.hold(to)
            if not await data.users.hold(by):
                raise UserGoneError
            project = await hold_own(data, project_id, by)
            if not is_there:
                raise NoNextOwnerError
            if to == by:
                return project
            await give(data, project, to, by=by)
            await data.project_members.give(project_id, by, Access.READ)
            given = await data.projects.one(project_id)
        if given is None:  # pragma: no cover
            raise UnknownProjectError(str(project_id))
        self._live.put(Change("project", project_id=project_id))
        return given


async def hold_own(data: Transaction, project_id: UUID, by: UUID) -> Project:
    """Hold a project until the end for its real owner, and return it.

    Raise ``UnknownProjectError`` for a user who does not see it, and
    ``NotAllowedError`` for one who does.
    """
    project = await data.projects.lock(project_id)
    if project is None or access_at(by, project.place_for(by)) is None:
        raise UnknownProjectError(str(project_id))
    if not is_owner(by, project.owner_id):
        raise NotAllowedError(str(project_id))
    return project


async def give(data: Transaction, project: Project, to: UUID, *, by: UUID) -> None:
    """Let a user own a project, which is held. The user is held too.

    A number goes behind its name when that user has another project with it. One in the
    archive keeps its name. Who had an access keeps it. The user needs none any more.
    """
    # The owner before gave it for the own account at the Git server.
    await data.credentials.remove(project.id)
    await data.project_members.end(project.id, to)
    name, number = project.name, 1
    while not await data.projects.give(project.id, to, name):
        number += 1
        behind = f"-{number}"
        name = project.name[: MAX_PLAIN_NAME - len(behind)].rstrip("-") + behind
    other = (name,) if name != project.name else ()
    await data.project_steps.add(
        project.id, ProjectAct.HANDED_OVER, by, *other, about_user=to
    )
