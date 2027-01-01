"""Find the repository that a run works on."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from uuid import uuid4

from benethos_officina_common.messaging.packs import StatesToChoose, WantedState
from benethos_officina_common.messaging.signs import Below
from benethos_officina_common.messaging.turns import Remote, RemoteState, Source
from benethos_officina_worker.copies.branches import commit_of, holds, stored_commit
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder, sweep_repositories
from benethos_officina_worker.copies.git import GitError, OnMachine
from benethos_officina_worker.copies.remotes import (
    fetch,
    fetched_branch,
    object_format,
    place_of,
    tags_of,
)
from benethos_officina_worker.copies.states import (
    PlacesOfStates,
    commit_of_state,
    states_in,
)
from benethos_officina_worker.shared.folders import names_below
from benethos_officina_worker.shared.signing_in import SignIn

_AUTHOR = ("-c", "user.name=Officina", "-c", "user.email=officina@example.org")


class NoStartError(CopyError):
    """The repository does not hold the branch at which a run would start."""


class NoSuchStateError(CopyError):
    """The repository does not hold the state that a person chose."""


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
    """The repositories of the projects.

    ``folder`` holds one for each name that a project can give.
    """

    def __init__(self, folder: Path | None = None) -> None:
        self._folder = folder

    def of(self, source: Source) -> Path:
        """Return the repository that a run works on, or raise ``CopyError``.

        The name in a source is a plain word, so it leads to no other place.
        """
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

    def sweep(self) -> None:
        """Remove what lost workers left half made. Raise ``OSError``."""
        if self._folder is not None:
            sweep_repositories(self._folder)

    def names(self) -> Below | None:
        """Return the names that a project can give, or ``None`` without a folder.

        Nobody looks whether each one is a repository. Raise ``OSError``.
        """
        if self._folder is None:
            return None
        return names_below(self._folder, with_links=True)

    def start_of(self, source: Source, sign_in: SignIn | None = None) -> Start:
        """Look up where a run starts, or raise ``CopyError``.

        A repository that may be made is made here when it is missing. It is empty, or
        a clone of the remote of the project. For a project with a remote it fetches
        first. A run goes on where its thread ended. Once the start of new threads
        holds that work, the run begins there.
        """
        if source.make and self._folder is not None:
            if source.remote is None:
                fill = _begin_empty
            else:
                fill = partial(_take_remote, remote=source.remote, sign_in=sign_in)
            _make(self._folder / source.repository, fill)
        folder = self.of(source)
        repository, remote = OnMachine(folder), None
        if source.remote is not None:
            remote = fetch(folder, source.remote, sign_in)
        of_new_threads = _start_of_new_threads(repository, source, remote)
        if source.branch is not None:
            commit = stored_commit(repository, source.branch)
            if commit is None:
                raise CopyError(
                    f"The run starts at the branch {source.branch}. The repository"
                    f" {source.repository} has no such branch."
                )
            if of_new_threads is None:
                return Start(source.branch, commit, remote)
            is_in = holds(repository, of_new_threads.commit, commit)
            return of_new_threads if is_in else Start(source.branch, commit, remote)
        if of_new_threads is not None:
            return of_new_threads
        if source.remote is None:
            raise CopyError("The start of the run could not be looked up.")
        raise _no_start_at(source.remote)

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

    def states(self, source: Source) -> StatesToChoose:
        """Return what of a repository can be chosen to take along.

        For a project with a remote these are its branches and tags as they were fetched
        last. Raise ``CopyError`` or ``GitError``.
        """
        return states_in(OnMachine(self.of(source)), _places_of(source))

    def chosen(self, source: Source, wanted: WantedState) -> tuple[Path, Start]:
        """Return the folder of a project and the state of it that a person chose.

        Nothing is fetched. Raise ``GitError``, or ``CopyError``, which is a
        ``NoSuchStateError`` when there is no such state.
        """
        folder = self.of(source)
        commit = commit_of_state(OnMachine(folder), _places_of(source), wanted)
        if commit is None:
            raise NoSuchStateError("The repository lacks the state that was chosen.")
        return folder, Start(wanted.name if wanted.kind == "branch" else None, commit)


def _start_of_new_threads(
    repository: OnMachine, source: Source, remote: RemoteState | None
) -> Start | None:
    """Return where a new thread of the project starts, or ``None`` when it cannot."""
    if source.remote is not None:
        return None if remote is None else Start(remote.branch, remote.commit, remote)
    if (branch := source.start_branch) is not None:
        commit = stored_commit(repository, branch)
        return None if commit is None else Start(branch, commit)
    try:
        branch = repository.git("rev-parse", "--abbrev-ref", "HEAD")
        commit = repository.git("rev-parse", "HEAD")
    except GitError:
        return None
    # Without a branch the commit itself is checked out.
    return Start(None if branch == "HEAD" else branch, commit)


def _places_of(source: Source) -> PlacesOfStates:
    if source.remote is None:
        return PlacesOfStates()
    address = source.remote.address
    return PlacesOfStates(place_of(address), tags_of(address))


def _start_known(folder: Path, source: Source) -> Start | None:
    """Return where a run would start, by what the repository holds already."""
    repository = OnMachine(folder)
    branch, place = source.branch or source.start_branch, "refs/heads/"
    if source.branch is None and source.remote is not None:
        place = place_of(source.remote.address)
        branch = fetched_branch(repository, source.remote)
        if branch is None:
            raise NeverFetchedError("Nothing was fetched yet from the remote.")
    if branch is None:
        branch = repository.git("rev-parse", "--abbrev-ref", "HEAD")
        if branch == "HEAD":
            return Start(None, repository.git("rev-parse", "HEAD"))
    commit = commit_of(repository, f"{place}{branch}")
    return None if commit is None else Start(branch, commit)


def _no_start_at(remote: Remote) -> CopyError:
    named = remote.branch
    what = "branch to start from" if named is None else f"branch {named}"
    return CopyError(f"The remote of the project has no {what}.")


def _make(folder: Path, fill: Callable[[Path], None]) -> None:
    """Make a repository, unless something is there already.

    ``fill`` puts it into a folder of another name, which gets its own as the last
    step. So a worker that is lost in the middle leaves none that looks whole.
    """
    if folder.exists():
        return
    unfinished = folder.with_name(f".{folder.name}.{uuid4().hex}")
    try:
        unfinished.mkdir()
        fill(unfinished)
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


def _begin_empty(folder: Path) -> None:
    """Make a repository with one empty commit."""
    repository = OnMachine(folder)
    repository.git("init", "--quiet", "--template=", "--initial-branch=main")
    begin = ("commit", "--quiet", "--allow-empty", "--message", "Begin")
    repository.git(*_AUTHOR, *begin)


def _take_remote(folder: Path, *, remote: Remote, sign_in: SignIn | None) -> None:
    """Make a repository with what the remote of a project holds.

    It gets no commit and no branch of its own. A copy of an agent would have such a
    branch beside those of the remote. What is checked out is the commit at which a
    run starts.
    """
    names = object_format(folder, remote.address, sign_in)
    repository = OnMachine(folder)
    repository.git(
        *("init", "--quiet", "--template=", "--initial-branch=main"),
        f"--object-format={names}",
    )
    found = fetch(folder, remote, sign_in)
    if found is None:
        raise _no_start_at(remote)
    repository.git("update-ref", "--no-deref", "HEAD", found.commit)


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
