"""Find the repository that a run works on."""

from __future__ import annotations

from pathlib import Path

from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.copies.git import GitError, OnMachine
from agent_xt_common.messaging.turns import Source


class Repositories:
    """The folder that the worker was started on, and those of the projects.

    ``folder`` holds a repository for each name that a project can give.
    """

    def __init__(self, directory: Path, folder: Path | None = None) -> None:
        self._directory = directory
        self._folder = folder

    def of(self, source: Source | None) -> Path:
        """Return the folder that a run works on, or raise ``CopyError``.

        A run without a source works on the folder of the worker, whatever that
        is. The name in a source is a plain word, so it leads to no other place.
        """
        if source is None:
            return self._directory
        name = source.repository
        if self._folder is None:
            raise CopyError(
                f"The project works on the repository {name}. This worker was started"
                " without a folder of repositories."
            )
        folder = self._folder / name
        if not folder.is_dir():
            raise CopyError(f"This worker has no repository with the name {name}.")
        if not _is_repository(folder):
            raise CopyError(
                f"The folder {name} of this worker is no Git repository with a commit."
            )
        return folder


def _is_repository(folder: Path) -> bool:
    repository = OnMachine(folder)
    try:
        # A folder inside of a repository has a prefix there.
        if repository.git("rev-parse", "--show-prefix"):
            return False
        repository.git("rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    except GitError:
        return False
    return True
