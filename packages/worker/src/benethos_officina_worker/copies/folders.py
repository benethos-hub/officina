"""Remove folders that hold more than plain files, and what a killed Git left."""

from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import sys
import time
from collections.abc import Callable, Iterable
from contextlib import suppress
from pathlib import Path

from benethos_officina_worker.shared.below import files_below, remove

_ID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
# A workplace, or what a run reads, before it gets its name. Whoever makes one gives it
# this name first.
_HALF_MADE = rf"{_ID}(?:\.reading)?\.[0-9a-f]{{32}}"
# The same two while they are removed. Their work is stored by then, or does not count.
_REMOVED = rf"{_ID}(?:\.reading)?\.removed"
_LEFT = re.compile(rf"{_HALF_MADE}|{_REMOVED}")
# The repository of a project before it gets its name. No name of a project begins
# with a dot.
_HALF_MADE_REPOSITORY = re.compile(r"\..+\.[0-9a-f]{32}")
# In seconds.
_OLD = 24 * 60 * 60

_log = logging.getLogger(__name__)


def remove_folder(folder: Path) -> None:
    """Remove a folder with everything in it, also what is read-only.

    A link is removed and what it leads to stays as it is.
    """

    def again(remove: Callable[[str], object], path: str, _: object) -> None:
        if not os.path.islink(path):
            os.chmod(path, stat.S_IRWXU)
        remove(path)

    if sys.version_info >= (3, 12):
        shutil.rmtree(folder, onexc=again)
    else:
        shutil.rmtree(folder, onerror=again)


def sweep(folder: Path) -> None:
    """Remove what workers left half made or half removed in the folder for workplaces.

    The workers of one machine share it, and another one can be at work in such a
    folder. So only one that nobody changed for a day goes. To get another name is no
    change of a folder.
    """
    left = [one for one in folder.iterdir() if _LEFT.fullmatch(one.name)]
    left += folder.glob("sources/*/.*")
    _remove_old(left)


def sweep_repositories(folder: Path) -> None:
    """Remove the repositories of projects that lost workers left half made."""
    _remove_old(
        one for one in folder.iterdir() if _HALF_MADE_REPOSITORY.fullmatch(one.name)
    )


def _remove_old(left: Iterable[Path]) -> None:
    for one in left:
        try:
            state = one.lstat()
            if stat.S_ISDIR(state.st_mode) and time.time() - state.st_mtime > _OLD:
                remove_folder(one)
        except OSError as error:
            name = type(error).__name__
            _log.warning("The folder %s is left over. %s", one.name, name)


def remove_locks(copy: Path) -> None:
    """Remove the locks that a Git left behind when it was killed.

    Call it only when nothing else runs in the copy. No branch has a name that ends
    like one of them.
    """
    inside = copy / ".git"
    for path, _ in list(files_below(inside, lambda name: name == "objects")):
        if path.suffix == ".lock":
            with suppress(FileNotFoundError):
                remove(copy, inside / path)
