"""Bring a confirmed result into the branch that the threads of a project start from."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from benethos_officina_worker.copies.branches import stored_commit
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import GitError, OnMachine

# How Git says that a person changed what it would write over.
_FILES_CHANGED = ("overwritten", "not uptodate", "lose untracked")


@dataclass(frozen=True)
class Brought:
    """What became of a result. The branch is the one that threads start from."""

    branch: str
    state: Literal["brought_in", "beside", "in_use", "to_check", "lost"]
    # Only with "to_check": where the branch is, and the files that an agent wrote in
    # another way than Git does by itself.
    start: str | None = None
    files: tuple[str, ...] = ()


# The last three fields of ``Brought``.
_Stays = tuple[Literal["beside", "lost", "to_check"], str | None, tuple[str, ...]]


def bring_in(
    folder: Path,
    commit: str,
    start_branch: str | None,
    *,
    with_files: bool,
    joins: str | None = None,
    in_doubt: bool = False,
) -> Brought:
    """Move the branch forward to a commit. To do it twice does no harm.

    Without ``start_branch`` it is the branch that is checked out. One that is checked
    out moves only ``with_files``, and then the files go along. ``joins`` is the work
    of the thread when an agent brought it together with the branch. The branch then
    moves only to what Git makes of both by itself, and not ``in_doubt``. Raise
    ``CopyError`` or ``GitError`` when nothing can be said.
    """
    repository = OnMachine(folder)
    branch = start_branch or _checked_out(repository)
    while True:
        known = stored_commit(repository, branch)
        if known is None:
            raise CopyError(f"The repository has no branch {branch}.")
        if _has(repository, known, commit):
            return Brought(branch, "brought_in")
        stays = _why_it_stays(repository, known, commit, joins, in_doubt=in_doubt)
        if stays is not None:
            return Brought(branch, *stays)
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


def _why_it_stays(
    repository: OnMachine, known: str, commit: str, joins: str | None, *, in_doubt: bool
) -> _Stays | None:
    """Say why the branch may not move from ``known`` to a commit, if it may not."""
    if not _has(repository, commit, known):
        return "beside", None, ()
    if joins is None:
        return None
    if not _has(repository, commit, joins):
        return "lost", None, ()
    own = _own_files(repository, known, joins, commit)
    return ("to_check", known, own) if own or in_doubt else None


def _checked_out(repository: OnMachine) -> str:
    branch = repository.git("rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        raise CopyError("No branch is checked out in the repository.")
    return branch


def _has(repository: OnMachine, commit: str, other: str) -> bool:
    """Say whether a commit has another one and everything before that."""
    return repository.git("rev-list", "--count", other, f"^{commit}") == "0"


def _own_files(
    repository: OnMachine, start: str, work: str, joined: str
) -> tuple[str, ...]:
    """Return the files in which a merge differs from the one that Git makes.

    A file with a conflict is always one of them. For some conflicts Git takes the
    file of one side as it is, and an agent can have decided the same. So the files
    that Git names count too. The merge of Git is made to compare and for nothing else.
    No file of the repository changes.
    """
    merge = ("merge-tree", "--write-tree", "-z", "--name-only", "--no-messages")
    # It ends with 1 when there is a conflict, and names the files behind the tree.
    said = repository.git(*merge, start, work, or_ends_with=1)
    tree, *in_conflict = said.split("\0")
    differs = ("diff-tree", "-r", "-z", "--name-only", "--no-renames")
    changed = repository.git(*differs, tree, joined).split("\0")
    return tuple(sorted({name for name in (*in_conflict, *changed) if name}))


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
