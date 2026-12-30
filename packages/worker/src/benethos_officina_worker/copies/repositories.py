"""Find the repository that a run works on."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from benethos_officina_common.messaging.signs import Below
from benethos_officina_common.messaging.turns import RemoteState, Source
from benethos_officina_worker.copies.branches import stored_commit
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.git import GitError, OnMachine
from benethos_officina_worker.copies.remotes import fetch
from benethos_officina_worker.shared.folders import names_below
from benethos_officina_worker.shared.signing_in import SignIn

_AUTHOR = ("-c", "user.name=Officina", "-c", "user.email=officina@example.org")


@dataclass(frozen=True)
class Start:
    """The branch and the commit at which a run starts."""

    branch: str | None
    commit: str
    # What was fetched before. Missing when the project has no remote, or a remote
    # without the branch that the project names.
    remote: RemoteState | None = None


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

    @property
    def has_folder(self) -> bool:
        """Whether the worker was started with a folder for the projects."""
        return self._folder is not None

    def names(self) -> Below | None:
        """Return the names that a project can give, or ``None`` without a folder.

        Nobody looks whether each one is a repository. Raise ``OSError``.
        """
        if self._folder is None:
            return None
        return names_below(self._folder, with_links=True)

    def start_of(self, source: Source, sign_in: SignIn | None = None) -> Start:
        """Look up where a run starts, or raise ``CopyError``.

        A repository that the system makes is made here when it is missing. For a
        project with a remote it fetches first.
        """
        if source.make and self._folder is not None:
            _make(self._folder / source.repository)
        folder = self.of(source)
        repository, remote = OnMachine(folder), None
        if source.remote is not None:
            remote = fetch(folder, source.remote, sign_in)
        if source.branch is not None:
            commit = stored_commit(repository, source.branch)
            if commit is None:
                raise CopyError(
                    f"The run starts at the branch {source.branch}. The repository"
                    f" {source.repository} has no such branch."
                )
            return Start(source.branch, commit, remote)
        if source.remote is not None:
            if remote is None:
                named = source.remote.branch
                what = "branch to start from" if named is None else f"branch {named}"
                raise CopyError(f"The remote of the project has no {what}.")
            return Start(remote.branch, remote.commit, remote)
        try:
            branch = repository.git("rev-parse", "--abbrev-ref", "HEAD")
            commit = repository.git("rev-parse", "HEAD")
        except GitError:
            raise CopyError("The start of the run could not be looked up.") from None
        # Without a branch the commit itself is checked out.
        return Start(None if branch == "HEAD" else branch, commit)


def _make(folder: Path) -> None:
    """Make a repository with one empty commit, unless something is there already."""
    if folder.exists():
        return
    # A worker that is lost in the middle leaves none that looks whole.
    unfinished = folder.with_name(f".{folder.name}.{uuid4().hex}")
    try:
        unfinished.mkdir()
        repository = OnMachine(unfinished)
        repository.git("init", "--quiet", "--template=", "--initial-branch=main")
        begin = ("commit", "--quiet", "--allow-empty", "--message", "Begin")
        repository.git(*_AUTHOR, *begin)
        unfinished.rename(folder)
    except (GitError, OSError):
        # Another worker can have been faster.
        if not folder.is_dir():
            raise CopyError(
                "The repository of the project could not be made."
            ) from None
    finally:
        if unfinished.exists():
            remove_folder(unfinished)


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
