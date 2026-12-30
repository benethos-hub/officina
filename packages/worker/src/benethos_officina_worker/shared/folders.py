"""The folders that a person keeps for a project, and what lies below a folder.

Agents read the folders of a project in place.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection
from pathlib import Path

from benethos_officina_common.messaging.signs import MAX_LISTED, Below
from benethos_officina_common.texts import is_repository_name


class FolderError(Exception):
    """A folder of the project cannot be read. The text says why."""


# Tells which folders the project names at this moment.
FindNames = Callable[[], Awaitable[Collection[str]]]


class Folders:
    """The folders that one project names.

    They lie below ``root``. It is missing when the worker was started without one.
    ``find_names`` is asked with every use, since a person can add and remove one.
    """

    def __init__(self, root: Path | None, find_names: FindNames) -> None:
        self._root = root
        self._find_names = find_names

    async def of(self, name: str) -> Path:
        """Return the folder with a name, or raise ``FolderError``.

        Ask for it with every use. A person can change what lies there.
        """
        names = await self._find_names()
        if name not in names:
            known = f" The project names: {', '.join(names)}." if names else ""
            raise FolderError(f"There is no place {name}.{known}")
        if self._root is None:
            raise FolderError("This worker does not reach the folders of the project.")
        folder = self._root / name
        # A link would lead out of the folder of all folders.
        if _is_link(folder) or not folder.is_dir():
            raise FolderError(f"This worker has no folder {name}.")
        return folder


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
        and (with_links or not _is_link(one))
    )
    return Below(names=tuple(names[:MAX_LISTED]), whole=len(names) <= MAX_LISTED)


def _is_link(folder: Path) -> bool:
    return folder.is_symlink() or folder.is_junction()
