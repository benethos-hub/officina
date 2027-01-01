"""A person adds, changes and removes the links of a project.

Each of them by itself, so that nobody undoes what somebody else did meanwhile.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager
from uuid import UUID

from benethos_officina_common.messaging.links import MAX_LINKS
from benethos_officina_common.states import ProjectAct
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.projects import LinkFields

# The layers above take this from here and not from the data.
__all__ = ["LinkFields", "Links", "NameRefusedError", "UnknownNameError"]


class UnknownNameError(Exception):
    """The project has no link of this name. The text says it."""


class NameRefusedError(Exception):
    """A link of this name cannot be added. The text says why."""


class Links:
    """The pages that a person names for the agents of a project to read.

    ``by`` is the user who does it. Every call raises ``UnknownProjectError`` when there
    is no such project.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def add_link(self, project_id: UUID, link: LinkFields, *, by: UUID) -> None:
        """Add a link behind the others, or raise ``NameRefusedError``."""
        async with self._changing(
            project_id, ProjectAct.LINK_ADDED, by, link["name"]
        ) as links:
            _refuse_taken(link["name"], _names(links))
            if len(links) >= MAX_LINKS:
                limit = f"The project has {MAX_LINKS} links, which is the limit."
                raise NameRefusedError(limit)
            links.append(link)

    async def change_link(
        self, project_id: UUID, name: str, link: LinkFields, *, by: UUID
    ) -> None:
        """Put a link in the place of the one of a name. Its own name can be another.

        Raise ``UnknownNameError`` or ``NameRefusedError``.
        """
        what = ProjectAct.LINK_CHANGED
        async with self._changing(project_id, what, by, name) as links:
            place = _place_of(name, _names(links))
            if link["name"] != name:
                _refuse_taken(link["name"], _names(links))
            links[place] = link

    async def remove_link(self, project_id: UUID, name: str, *, by: UUID) -> None:
        """Remove a link, or raise ``UnknownNameError``."""
        what = ProjectAct.LINK_REMOVED
        async with self._changing(project_id, what, by, name) as links:
            del links[_place_of(name, _names(links))]

    @asynccontextmanager
    async def _changing(
        self, project_id: UUID, what: ProjectAct, by: UUID, about: str
    ) -> AsyncIterator[list[LinkFields]]:
        """Hand out the links, and store what becomes of the list.

        What was done is kept, unless the list is as it was.
        The coordinator of the project can change its links at the same time.
        """
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            links = list(project.links)
            yield links
            await data.projects.change(project_id, {"links": links})
            if links != list(project.links):
                await data.project_steps.add(project_id, what, by, about)
        self._live.put(Change("project", project_id=project_id))


def _names(links: Collection[LinkFields]) -> list[str]:
    return [one["name"] for one in links]


def _place_of(name: str, names: list[str]) -> int:
    if name not in names:
        raise UnknownNameError(f"The project has no link {name}.")
    return names.index(name)


def _refuse_taken(name: str, names: Collection[str]) -> None:
    if name in names:
        raise NameRefusedError(f"The project has a link {name} already.")
