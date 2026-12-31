"""Find the repository that a run works on."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from benethos_officina_common.messaging.signs import Below
from benethos_officina_common.messaging.turns import RemoteState, Source
from benethos_officina_worker.copies.branches import commit_of, stored_commit
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.git import GitError, OnMachine
from benethos_officina_worker.copies.remotes import fetch, place_of
from benethos_officina_worker.shared.folders import names_below
from benethos_officina_worker.shared.signing_in import SignIn

_AUTHOR = ("-c", "user.name=Officina", "-c", "user.email=officina@example.org")


class NoStartError(CopyError):
    """The repository does not hold the branch at which a run would start."""


class NeverFetchedError(CopyError):
    """Nothing was fetched yet from the remote of a project."""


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

    def known_start(self, source: Source) -> tuple[Path, Start]:
        """Return the folder of a project and where a run would start there now.

        Nothing is fetched and nothing is made. For a project with a remote it is what
        was fetched last. Raise ``CopyError``, which is a ``NeverFetchedError`` before
        the first time and a ``NoStartError`` when the branch is not there.
        """
        folder = self.of(source)
        try:
            start = _start_known(folder, source)
        except GitError:
            raise CopyError("The start of a run could not be looked up.") from None
        if start is None:
            raise NoStartError("The repository lacks the branch that a run starts at.")
        return folder, start


def _start_known(folder: Path, source: Source) -> Start | None:
    """Return where a run would start, by what the repository holds already."""
    repository = OnMachine(folder)
    branch, place = source.branch or source.start_branch, "refs/heads/"
    if source.branch is None and source.remote is not None:
        branch, place = source.remote.branch, place_of(source.remote.address)
        names = repository.git("for-each-ref", "--format=%(refname)", place)
        first, *more = names.splitlines() or [""]
        if not first:
            raise NeverFetchedError("Nothing was fetched yet from the remote.")
        if branch is None:
            # Only the remote itself knows which one of several it names.
            if more:
                return None
            branch = first.removeprefix(place)
    if branch is None:
        branch = repository.git("rev-parse", "--abbrev-ref", "HEAD")
        if branch == "HEAD":
            return Start(None, repository.git("rev-parse", "HEAD"))
    commit = commit_of(repository, f"{place}{branch}")
    return None if commit is None else Start(branch, commit)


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
