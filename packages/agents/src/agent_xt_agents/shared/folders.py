"""The folders that a person keeps for a project. Agents read them in place."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path


class FolderError(Exception):
    """A folder of the project cannot be read. The text says why."""


class Folders:
    """The folders that one project names.

    They lie below ``root``. It is missing when the worker was started without one.
    """

    def __init__(self, root: Path | None, names: Collection[str]) -> None:
        self._root = root
        self._names = names

    def of(self, name: str) -> Path:
        """Return the folder with a name, or raise ``FolderError``.

        Ask for it with every use. A person can change what lies there.
        """
        if name not in self._names:
            known = ", ".join(self._names)
            raise FolderError(f"There is no place {name}. The project names: {known}.")
        if self._root is None:
            raise FolderError("This worker does not reach the folders of the project.")
        folder = self._root / name
        # A link would lead out of the folder of all folders.
        if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
            raise FolderError(f"This worker has no folder {name}.")
        return folder
