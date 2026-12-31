"""Remove folders that hold more than plain files, and what a killed Git left."""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from benethos_officina_worker.shared.below import files_below, remove


def remove_folder(folder: Path) -> None:
    """Remove a folder with everything in it, also what is read-only.

    A link is removed and what it leads to stays as it is.
    """

    def again(remove: Callable[[str], object], path: str, _: BaseException) -> None:
        if not os.path.islink(path):
            os.chmod(path, stat.S_IRWXU)
        remove(path)

    shutil.rmtree(folder, onexc=again)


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
