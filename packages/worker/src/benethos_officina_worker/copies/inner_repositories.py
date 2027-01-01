"""Take in the files of a repository that lies inside of a copy.

Git keeps a pointer for such a folder and none of its files. It refuses a folder whose
repository has no commit. An agent can begin a repository in its copy, and so can a
program that sets up a new project. The files in there are work of the agent all the
same.

A second working tree of the copy itself looks like one. It holds the files of the copy
once more, so it is left out.
"""

from __future__ import annotations

import logging
import posixpath
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Final
from uuid import uuid4

from benethos_officina_worker.copies.git import Repository
from benethos_officina_worker.shared.below import (
    PathChangedError,
    entries_of,
    move,
    open_to_read,
)
from benethos_officina_worker.shared.parts import WORKING_COPY

# How Git marks a pointer to a commit of another repository.
_POINTER: Final = "160000"
# How many names one call of Git gets. The words of a call have a limit.
_AT_ONCE: Final = 100
# Where a copy keeps what belongs to its second working trees, each under a name.
_TREES: Final = (".git", "worktrees")
# More than a path has. In bytes.
_LONGEST: Final = 10_000

_log = logging.getLogger(__name__)


def dissolve_inner_repositories(copy: Repository, workplace: Path, start: str) -> None:
    """Make plain folders of the repositories that were begun inside of a copy.

    What Git keeps in them moves out of the copy and goes with the workplace. Their
    files are new to the copy then. A second working tree of the copy moves out as a
    whole. A submodule that the commit ``start`` has stays as it is. So does a pointer
    whose folder is empty, such as one that came with a merge.
    """
    folder = workplace / WORKING_COPY
    pointers = [
        path
        for path in _new_pointers(copy, start)
        if _holds_something(workplace, folder / path)
    ]
    # Git looks for no file behind a pointer, also when the repository is gone.
    for first in range(0, len(pointers), _AT_ONCE):
        some = pointers[first : first + _AT_ONCE]
        copy.git("update-index", "--force-remove", "--", *some)
    inner, trees = set[str](), set[str]()
    # One can lie inside of another one. Git names it once the outer one is gone.
    while True:
        names = _new_to(copy)
        if found := _second_trees(workplace, names) - trees:
            trees |= found
            places = found
        elif found := {one[:-1] for one in names if one.endswith("/")} - inner:
            inner |= found
            places = {f"{path}/.git" for path in found}
        else:
            break
        for place in places:
            move(workplace, folder / place, workplace / uuid4().hex)
    if plain := inner.union(pointers) - trees:
        _log.warning("%s repositories in a copy became plain folders.", len(plain))
    if trees:
        _log.warning("%s second working trees of a copy were left out.", len(trees))


def _new_pointers(copy: Repository, start: str) -> list[str]:
    """Return the paths at which the next commit has a pointer and ``start`` none."""
    said = copy.git(
        *("diff-index", "--cached", "--raw", "-z", "--no-renames"),
        # The settings of a copy can hide a pointer.
        *("--ignore-submodules=none", start, "--"),
    ).split("\0")
    # Each change comes as two parts: what is said about it, and its path.
    changes = zip(said[::2], said[1::2], strict=False)
    return [path for about, path in changes if _adds_a_pointer(about)]


def _adds_a_pointer(about: str) -> bool:
    before, after, *_ = about.removeprefix(":").split()
    return after == _POINTER != before


def _holds_something(workplace: Path, folder: Path) -> bool:
    try:
        _, count = entries_of(workplace, folder, 0)
    except (FileNotFoundError, NotADirectoryError, PathChangedError):
        # Something else is there, or nothing. Git takes the pointer out by itself.
        return False
    return count > 0


def _new_to(copy: Repository) -> list[str]:
    """Return the files that Git does not know yet, without those that it ignores.

    A folder with a repository of its own stands for its files, with a slash at its end.
    Git does not look into it.
    """
    said = copy.git("ls-files", "--others", "--exclude-standard", "-t", "-z")
    # A mark stands in front of each name. A name can begin with a space.
    return [one.removeprefix("? ") for one in said.split("\0")]


def _second_trees(workplace: Path, names: Iterable[str]) -> set[str]:
    """Return the folders of these files that are second working trees of the copy.

    One inside of another one is not among them.
    """
    kept = workplace.joinpath(WORKING_COPY, *_TREES)
    try:
        entries, _ = entries_of(workplace, kept, sys.maxsize)
    except OSError:
        # The copy has none. That is so nearly always.
        return set()
    known = {one.name for one in entries}
    folders = {folder for name in names for folder in _around(name)}
    trees = {one for one in folders if _kept_as(workplace, one) in known}
    return {one for one in trees if trees.isdisjoint(_around(one))}


def _around(name: str) -> Iterator[str]:
    """Return the folders that a file lies in, the innermost one first."""
    while "/" in name:
        name = name.rpartition("/")[0]
        yield name


def _kept_as(workplace: Path, path: str) -> str | None:
    """Return the name under which the copy keeps a folder as a second working tree.

    A file in the folder says it, with a path. That is the one of the container in which
    the agent worked, or a relative one. So its end counts.
    """
    try:
        file = open_to_read(workplace, workplace / WORKING_COPY / path / ".git")
    except OSError:
        return None
    with file:
        said = file.read(_LONGEST).decode(errors="replace")
    leads_to = posixpath.join(WORKING_COPY, path, said.removeprefix("gitdir:").strip())
    *_, copy, git, trees, name = ("", "", "", *posixpath.normpath(leads_to).split("/"))
    return name if (copy, git, trees) == (WORKING_COPY, *_TREES) else None
