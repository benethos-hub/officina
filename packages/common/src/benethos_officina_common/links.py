"""Tells a link from the folder or the file that it leads to."""

from __future__ import annotations

import stat
import sys
from pathlib import Path


def is_link(path: Path) -> bool:
    """Say whether a path is a link. A junction of Windows is one too."""
    if path.is_symlink():
        return True
    # Each system has a branch of its own. So mypy takes neither for unreachable.
    if sys.platform == "win32":
        # Path.is_junction does the same, from Python 3.12 on.
        try:
            tag = path.lstat().st_reparse_tag
        except OSError:
            return False
        return tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    else:
        return False
