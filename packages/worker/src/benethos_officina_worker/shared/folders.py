"""The folders that an agent reads by a name, and what lies below a folder.

Such a folder holds the source code behind a link of the project.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from benethos_officina_common.links import is_link
from benethos_officina_common.messaging.signs import MAX_LISTED, Below
from benethos_officina_common.texts import is_repository_name


class FolderError(Exception):
    """A folder cannot be read. The text says why."""


@dataclass(frozen=True)
class Source:
    """The source code behind a link, as this worker fetched it."""

    path: Path
    # The beginning of the name of the commit. An empty repository has none.
    commit: str | None


# Returns the source code behind the link with a name, or nothing without such a link.
FindSource = Callable[[str], Awaitable[Source | None]]


@dataclass(frozen=True)
class Folder:
    """A folder that an agent reads."""

    path: Path
    # The name of the link that leads to what lies there. Without one it is no source
    # from outside.
    link: str | None = None
    # The commit of such a source, when it has one.
    commit: str | None = None


class Folders:
    """The source code behind the links of one project, each under the name of its link.

    ``find_source`` is asked with every use, since a person can remove a link.
    """

    def __init__(self, find_source: FindSource) -> None:
        self._find_source = find_source

    async def of(self, name: str) -> Folder:
        """Return the folder with a name, or raise ``FolderError``."""
        source = await self._find_source(name)
        if source is None:
            raise FolderError(f"There is no place {name}.")
        return Folder(source.path, name, source.commit)


def names_below(folder: Path, *, with_links: bool = False) -> Below:
    """Return the names of the folders below one. Raise ``OSError``.

    A name that no project can give is left out. So are links, unless ``with_links``
    says that they count.
    """
    names = sorted(
        one.name
        for one in folder.iterdir()
        if is_repository_name(one.name)
        and one.is_dir()
        and (with_links or not is_link(one))
    )
    return Below(names=tuple(names[:MAX_LISTED]), whole=len(names) <= MAX_LISTED)
