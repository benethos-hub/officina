"""The source code behind the links of a project, for one agent."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Collection
from pathlib import Path
from uuid import UUID

from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_worker.copies.sources import SourceError, Sources
from benethos_officina_worker.shared.folders import FolderError
from benethos_officina_worker.web.pages import PageError, checked

FindLinks = Callable[[], Awaitable[Collection[ProjectLink]]]


class SourcesOfAgent:
    """Finds the source code behind a link by its name.

    ``find_links`` is asked with every use, since a person can remove a link.
    """

    def __init__(
        self, sources: Sources, project_id: UUID, find_links: FindLinks
    ) -> None:
        self._sources = sources
        self._project_id = project_id
        self._find_links = find_links
        # An agent can read several files at once. One of the calls fetches them.
        self._fetching = asyncio.Lock()

    async def of(self, name: str) -> Path | None:
        """Return the folder with the files, or ``None`` when no link has the name.

        They are fetched when there is no copy of the last day. Raise ``FolderError``.
        """
        links = await self._find_links()
        link = next((one for one in links if one.name == name), None)
        if link is None:
            return None
        async with self._fetching:
            return await self._behind(link)

    async def _behind(self, link: ProjectLink) -> Path:
        address = link.address.rstrip("/")
        copy = self._sources.fresh(self._project_id, address)
        if copy is not None:
            return copy
        try:
            found = await checked(address, inside=link.inside)
            ip = f"[{found.ip}]" if ":" in found.ip else found.ip
            return await asyncio.to_thread(
                self._sources.fetch,
                self._project_id,
                address,
                f"{found.host}:{found.port}:{ip}",
            )
        except (PageError, SourceError) as error:
            raise FolderError(
                f"The link {link.name} cannot be read as source code. {error} When"
                " it leads to a page, use read_page."
            ) from None
