"""Take in the files of a repository that lies inside of a copy.

Git keeps a pointer for such a folder and none of its files. It refuses a folder whose
repository has no commit. An agent can begin a repository in its copy, and so can a
program that sets up a new project. The files in there are work of the agent all the
same.
"""

from __future__ import annotations

from itertools import batched
from pathlib import Path
from typing import Final
from uuid import uuid4

from agent_xt_agents.copies.git import Repository
from agent_xt_agents.shared.below import PathChangedError, entries_of, move
from agent_xt_agents.shared.parts import WORKING_COPY

# How Git marks a pointer to a commit of another repository.
_POINTER: Final = "160000"
# How many names one call of Git gets. The words of a call have a limit.
_AT_ONCE: Final = 100


def dissolve_inner_repositories(copy: Repository, workplace: Path, start: str) -> int:
    """Make plain folders of the repositories that were begun inside of a copy.

    What Git keeps in them moves out of the copy and goes with the workplace. Their
    files are new to the copy then. A submodule that the commit ``start`` has stays as
    it is. So does a pointer whose folder is empty, such as one that came with a merge.
    Return how many there were.
    """
    folder = workplace / WORKING_COPY
    pointers = [
        path
        for path in _new_pointers(copy, start)
        if _holds_something(workplace, folder / path)
    ]
    # Git looks for no file behind a pointer, also when the repository is gone.
    for some in batched(pointers, _AT_ONCE, strict=False):
        copy.git("update-index", "--force-remove", "--", *some)
    moved: set[str] = set()
    # One can lie inside of another one. Git names it once the outer one is dissolved.
    while found := _found(copy) - moved:
        for path in found:
            kept = workplace / f"{uuid4().hex}.git"
            move(workplace, folder / path / ".git", kept)
        moved |= found
    return len(moved.union(pointers))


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


def _found(copy: Repository) -> set[str]:
    """Return the folders with a repository of their own that Git does not know yet.

    One that Git ignores is not among them.
    """
    said = copy.git("ls-files", "--others", "--exclude-standard", "-t", "-z")
    # A mark stands in front of each name. A name can begin with a space.
    names = (one.removeprefix("? ") for one in said.split("\0"))
    # Git names files here, and a folder only when it does not look into it.
    return {name.removesuffix("/") for name in names if name.endswith("/")}
