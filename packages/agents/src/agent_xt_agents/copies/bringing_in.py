"""Bring a confirmed result into the branch that the threads of a project start from."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agent_xt_agents.copies.branches import stored_commit
from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.copies.git import GitError, OnMachine

# How Git says that a person changed what it would write over.
_FILES_CHANGED = ("overwritten", "not uptodate", "lose untracked")


@dataclass(frozen=True)
class Brought:
    """What became of a result. The branch is the one that threads start from."""

    branch: str
    state: Literal["brought_in", "beside", "in_use"]


def bring_in(
    folder: Path, commit: str, start_branch: str | None, *, with_files: bool
) -> Brought:
    """Move the branch forward to a commit. To do it twice does no harm.

    Without ``start_branch`` it is the branch that is checked out. One that is checked
    out moves only ``with_files``, and then the files go along. Raise ``CopyError``
    or ``GitError`` when nothing can be said.
    """
    repository = OnMachine(folder)
    branch = start_branch or _checked_out(repository)
    while True:
        known = stored_commit(repository, branch)
        if known is None:
            raise CopyError(f"The repository has no branch {branch}.")
        if _has(repository, known, commit):
            return Brought(branch, "brought_in")
        if not _has(repository, commit, known):
            return Brought(branch, "beside")
        places = _places_of(repository, branch)
        if places and not (with_files and places == [folder.resolve()]):
            return Brought(branch, "in_use")
        try:
            if places:
                merge = ("merge", "--quiet", "--ff-only", "--no-overwrite-ignore")
                repository.git(*merge, commit)
            else:
                # Git refuses it when the branch is not at the known commit any more.
                name = f"refs/heads/{branch}"
                repository.git("update-ref", name, commit, known)
        except GitError as error:
            # Another worker or a person can have been faster.
            if stored_commit(repository, branch) != known:
                continue
            if places and error.is_about(*_FILES_CHANGED):
                return Brought(branch, "in_use")
            raise


def _checked_out(repository: OnMachine) -> str:
    branch = repository.git("rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        raise CopyError("No branch is checked out in the repository.")
    return branch


def _has(repository: OnMachine, commit: str, other: str) -> bool:
    """Say whether a commit has another one and everything before that."""
    return repository.git("rev-list", "--count", other, f"^{commit}") == "0"


def _places_of(repository: OnMachine, branch: str) -> list[Path]:
    """Return the folders in which a branch is checked out."""
    places: list[Path] = []
    folder = Path()
    for line in repository.git("worktree", "list", "--porcelain").splitlines():
        what, _, value = line.partition(" ")
        if what == "worktree":
            folder = Path(value)
        elif line == f"branch refs/heads/{branch}":
            places.append(folder.resolve())
    return places
