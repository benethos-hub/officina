"""Remove folders that hold more than plain files."""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path


def remove_folder(folder: Path) -> None:
    """Remove a folder with everything in it, also what is read-only."""

    def again(remove: Callable[[str], object], path: str, _: BaseException) -> None:
        os.chmod(path, stat.S_IRWXU)
        remove(path)

    shutil.rmtree(folder, onexc=again)
