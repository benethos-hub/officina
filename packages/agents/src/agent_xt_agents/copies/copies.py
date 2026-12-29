"""Make the working copies of the agents."""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

from agent_xt_agents.copies.git import GitError, git
from agent_xt_common.messaging.turns import WorkingCopy


class CopyError(Exception):
    """An agent cannot work in its copy. The text names no path of the machine."""


class Copies:
    """The working copies below one folder.

    ``source`` is the repository that the worker was started on. The workers of
    one machine share both folders.
    """

    def __init__(self, source: Path, folder: Path | None) -> None:
        self._source = source
        self._folder = folder

    def open(self, run_id: UUID, copy: WorkingCopy, *, new: bool) -> Path:
        """Return the folder of a copy, or raise ``CopyError``.

        ``new`` says that its owner did nothing yet. The copy is then made when
        it is not there.
        """
        folder = self._of(copy.owner)
        if folder.is_dir():
            return folder
        if not new:
            raise CopyError("The working copy is not on this machine.")
        self._make(run_id, copy, folder)
        return folder

    def _of(self, owner: UUID) -> Path:
        if self._folder is None:
            raise CopyError("This worker has no folder for working copies.")
        return self._folder / str(owner)

    def _make(self, run_id: UUID, copy: WorkingCopy, folder: Path) -> None:
        origin = self._source if copy.origin is None else self._of(copy.origin)
        if not origin.is_dir():
            raise CopyError(
                "The working copy of the agent above is not on this machine."
            )
        # A worker that is lost in the middle leaves no copy that looks whole.
        unfinished = folder.with_name(f"{folder.name}.{uuid4().hex}")
        try:
            _clone(origin, unfinished, branch_of(run_id, copy.owner), copy.owner)
            unfinished.rename(folder)
        except GitError:
            raise CopyError(
                "No working copy could be made. The folder of the worker has to be"
                " a Git repository with a commit."
            ) from None
        except OSError:
            # Another worker can have been faster with the same copy.
            if not folder.is_dir():
                raise CopyError("No working copy could be made.") from None
        finally:
            if unfinished.exists():
                remove_folder(unfinished)


def branch_of(run_id: UUID, owner: UUID) -> str:
    """Return the name of the branch on which the agents of a copy work."""
    return f"agent-xt/{run_id.hex[:8]}/{owner.hex[:8]}"


def _clone(origin: Path, folder: Path, branch: str, owner: UUID) -> None:
    git(
        folder.parent,
        # The log of a clone would name the folder that it was made from.
        *("-c", "core.logAllRefUpdates=false"),
        *("clone", "--quiet"),
        # Otherwise a clone on the same disk shares files with its origin.
        "--no-local",
        # No hooks from the settings of the machine.
        "--template=",
        *("--config", "user.name=An agent of agent-xt"),
        *("--config", f"user.email=agent-{owner.hex[:8]}@example.org"),
        *("--", str(origin), str(folder)),
    )
    git(folder, "remote", "remove", "origin")
    git(folder, "switch", "--quiet", "--create", branch, "HEAD")


def remove_folder(folder: Path) -> None:
    """Remove a folder with everything in it, also what is read-only."""

    def again(remove: Callable[[str], object], path: str, _: BaseException) -> None:
        os.chmod(path, stat.S_IRWXU)
        remove(path)

    shutil.rmtree(folder, onexc=again)
