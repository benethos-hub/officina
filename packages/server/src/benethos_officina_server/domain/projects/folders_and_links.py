"""A person adds, changes and removes the folders and the links of a project.

Each of them by itself, so that nobody undoes what somebody else did meanwhile.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager
from uuid import UUID

from benethos_officina_common.messaging.links import MAX_LINKS
from benethos_officina_common.states import ProjectAct
from benethos_officina_common.texts import MAX_FOLDERS
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.records import LinkFields

# The layers above take this from here and not from the data.
__all__ = ["FoldersAndLinks", "LinkFields", "NameRefusedError", "UnknownNameError"]


class UnknownNameError(Exception):
    """The project has no folder or no link of this name. The text says it."""


class NameRefusedError(Exception):
    """A folder or a link of this name cannot be added. The text says why."""


class FoldersAndLinks:
    """What a person names for the agents of a project to read.

    ``by`` is the user who does it. Every call raises ``UnknownProjectError`` when there
    is no such project.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def add_folder(
        self, project_id: UUID, name: str, *, by: UUID | None = None
    ) -> None:
        """Add a folder behind the others, or raise ``NameRefusedError``."""
        async with self._changing(project_id, ProjectAct.FOLDER_ADDED, by, name) as (
            folders,
            _,
        ):
            _refuse_taken("folder", name, folders)
            _refuse_too_many("folders", len(folders), MAX_FOLDERS)
            folders.append(name)

    async def remove_folder(
        self, project_id: UUID, name: str, *, by: UUID | None = None
    ) -> None:
        """Remove a folder, or raise ``UnknownNameError``."""
        async with self._changing(project_id, ProjectAct.FOLDER_REMOVED, by, name) as (
            folders,
            _,
        ):
            del folders[_place_of("folder", name, folders)]

    async def add_link(
        self, project_id: UUID, link: LinkFields, *, by: UUID | None = None
    ) -> None:
        """Add a link behind the others, or raise ``NameRefusedError``."""
        async with self._changing(
            project_id, ProjectAct.LINK_ADDED, by, link["name"]
        ) as (_, links):
            _refuse_taken("link", link["name"], _names(links))
            _refuse_too_many("links", len(links), MAX_LINKS)
            links.append(link)

    async def change_link(
        self, project_id: UUID, name: str, link: LinkFields, *, by: UUID | None = None
    ) -> None:
        """Put a link in the place of the one of a name. Its own name can be another.

        Raise ``UnknownNameError`` or ``NameRefusedError``.
        """
        async with self._changing(project_id, ProjectAct.LINK_CHANGED, by, name) as (
            _,
            links,
        ):
            place = _place_of("link", name, _names(links))
            if link["name"] != name:
                _refuse_taken("link", link["name"], _names(links))
            links[place] = link

    async def remove_link(
        self, project_id: UUID, name: str, *, by: UUID | None = None
    ) -> None:
        """Remove a link, or raise ``UnknownNameError``."""
        async with self._changing(project_id, ProjectAct.LINK_REMOVED, by, name) as (
            _,
            links,
        ):
            del links[_place_of("link", name, _names(links))]

    @asynccontextmanager
    async def _changing(
        self, project_id: UUID, what: ProjectAct, by: UUID | None, about: str
    ) -> AsyncIterator[tuple[list[str], list[LinkFields]]]:
        """Hand out the folders and the links, and store what becomes of the two lists.

        What was done is kept, unless both lists are as they were.
        The coordinator of the project can change its links at the same time.
        """
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            folders, links = list(project.folders), list(project.links)
            yield folders, links
            if (folders, links) == (list(project.folders), list(project.links)):
                return
            await data.projects.change(project_id, {"folders": folders, "links": links})
            await data.project_steps.add(project_id, what, by, about)
        self._live.put(Change("project", project_id=project_id))


def _names(links: Collection[LinkFields]) -> list[str]:
    return [one["name"] for one in links]


def _place_of(what: str, name: str, names: list[str]) -> int:
    if name not in names:
        raise UnknownNameError(f"The project has no {what} {name}.")
    return names.index(name)


def _refuse_taken(what: str, name: str, names: Collection[str]) -> None:
    if name in names:
        raise NameRefusedError(f"The project has a {what} {name} already.")


def _refuse_too_many(what: str, count: int, most: int) -> None:
    if count >= most:
        raise NameRefusedError(f"The project has {most} {what}, which is the limit.")
