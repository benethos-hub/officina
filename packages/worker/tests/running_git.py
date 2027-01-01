"""Git as the tests of the worker run it, outside of what they test."""

from __future__ import annotations

import subprocess
from pathlib import Path


def run_git(folder: Path, *arguments: str) -> str:
    """Run Git in a folder and return what it says, without the space around it.

    A test fails when Git refuses.
    """
    done = subprocess.run(
        ["git", *arguments],
        cwd=folder,
        check=True,
        capture_output=True,
        # Git writes names so on every system.
        encoding="utf-8",
    )
    return done.stdout.strip()
