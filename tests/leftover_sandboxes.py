"""Remove the containers of the sandbox that a broken-off round of tests left behind.

A test removes the containers that it started. A round that is killed does not get
that far. The next round that uses the sandbox removes them.

A container counts as left over when it mounts a folder that pytest made for a
round, and that round has ended. pytest keeps a file in the folder of a running
round that holds its process number. A container that mounts another folder is not
looked at, so that of a system that is running stays.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from benethos_officina_worker.shared.containers import Containers

# The name that the container of a sandbox with a network has at its end.
_NETWORK = "-network"


def folder_of_the_rounds(basetemp: Path) -> Path | None:
    """Return the folder that pytest numbers its rounds in, for this user.

    A folder that was named with ``--basetemp`` is not below it.
    """
    for folder in basetemp.resolve().parents:
        if folder.name.startswith("pytest-of-"):
            return folder
    return None


def left_over(
    containers: Iterable[tuple[str, Iterable[str]]],
    rounds: Path,
    runs: Callable[[int], bool],
) -> set[str]:
    """Return the names of the sandboxes whose round of tests has ended.

    Each container is given by its name and the folders that it mounts.
    """
    found = set()
    for name, mounted in containers:
        for source in map(Path, mounted):
            if not source.is_relative_to(rounds):
                continue
            below = source.relative_to(rounds).parts
            if below and _has_ended(rounds / below[0], runs):
                found.add(name.removesuffix(_NETWORK))
    return found


def remove_left_over(image: str, basetemp: Path) -> None:
    """Remove the containers and networks of the rounds of tests that have ended."""
    # A test on Windows cannot ask whether a process runs, without ending it.
    rounds = folder_of_the_rounds(basetemp)
    if sys.platform != "win32" and rounds is not None:
        sandboxes = Containers(image)
        for name in left_over(_sandboxes(), rounds, _runs):
            sandboxes.remove(name)


def _has_ended(folder: Path, runs: Callable[[int], bool]) -> bool:
    try:
        number = int((folder / ".lock").read_text(encoding="utf-8"))
    except FileNotFoundError:
        # pytest removes the file when a round ends.
        return True
    except (OSError, ValueError):
        return False
    return not runs(number)


def _runs(process: int) -> bool:
    try:
        os.kill(process, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _sandboxes() -> list[tuple[str, list[str]]]:
    """Return each container of a sandbox with the folders that it mounts."""
    listed = _docker("ps", "--all", "--quiet", "--filter", "label=officina=sandbox")
    if not listed.split():
        return []
    # A container can be gone by now. The others are still described.
    told: list[dict[str, Any]] = json.loads(_docker("inspect", *listed.split()) or "[]")
    return [
        (
            one["Name"].removeprefix("/"),
            [mount["Source"] for mount in one["Mounts"] if mount["Type"] == "bind"],
        )
        for one in told
    ]


def _docker(*words: str) -> str:
    done = subprocess.run(
        ["docker", *words], capture_output=True, text=True, check=False, timeout=60
    )
    return done.stdout
