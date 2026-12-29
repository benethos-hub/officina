"""Make the working copies of the agents and keep what was done in them."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel

from agent_xt_agents.copies.branches import (
    branch_of,
    clone,
    commit_the_rest,
    give_branch,
    stored_commit,
)
from agent_xt_agents.copies.folders import remove_folder
from agent_xt_agents.copies.git import GitError
from agent_xt_common.messaging.events import BranchStoredData
from agent_xt_common.messaging.turns import WorkingCopy


class CopyError(Exception):
    """Something cannot be done with a copy. The text names no path."""


class _Note(BaseModel):
    """What the worker writes down beside a copy when it makes it."""

    # The owner of the copy that it was made from.
    origin: UUID | None
    # The commit with which it began.
    start: str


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

    def store(self, run_id: UUID, copy: WorkingCopy) -> BranchStoredData | None:
        """Take the work in a copy into the repository that the copy came from.

        What is not committed is committed first. Return ``None`` when nothing was
        changed. From then on the copy cannot be opened any more. Raise
        ``CopyError`` when the work stays where it is. To store it twice does no
        harm.
        """
        branch, folder = branch_of(run_id, copy.owner), self._withdrawn(copy.owner)
        if folder is None:
            commit = self._stored_before(copy, branch)
        else:
            origin = self._origin(copy)
            try:
                start = self._note(copy.owner).start
                commit = commit_the_rest(folder, start)
                if commit is not None:
                    branch = give_branch(folder, origin, branch, commit, start)
            except (GitError, OSError, ValueError):
                raise CopyError("The work in the copy could not be stored.") from None
        if commit is None:
            return None
        return BranchStoredData(branch=branch, commit=commit, origin=copy.origin)

    def _stored_before(self, copy: WorkingCopy, branch: str) -> str | None:
        """Return the commit of a copy that is gone, or that was never made.

        A worker can be lost after it removed the copy and before it reported the
        branch.
        """
        try:
            return stored_commit(self._origin(copy), branch)
        except (CopyError, GitError):
            return None

    def remove(self, copy: WorkingCopy) -> None:
        """Remove a copy whose work is stored. One that is gone does no harm."""
        folder = self._withdrawn(copy.owner)
        # A part of a copy must not look like a copy whose work is not stored.
        removed = self._of(copy.owner).with_suffix(".removed")
        if folder is not None:
            folder.rename(removed)
        self.let_go(copy)
        if removed.exists():
            remove_folder(removed)

    def let_go(self, copy: WorkingCopy) -> None:
        """Forget a copy. Its folder stays, and it holds back no other one."""
        self._note_file(copy.owner).unlink(missing_ok=True)

    def _of(self, owner: UUID) -> Path:
        if self._folder is None:
            raise CopyError("This worker has no folder for working copies.")
        return self._folder / str(owner)

    def _note_file(self, owner: UUID) -> Path:
        return self._of(owner).with_suffix(".json")

    def _note(self, owner: UUID) -> _Note:
        return _Note.model_validate_json(self._note_file(owner).read_bytes())

    def _origin(self, copy: WorkingCopy) -> Path:
        """Return the folder of the repository that a copy is made from."""
        origin = self._source if copy.origin is None else self._of(copy.origin)
        if not origin.is_dir():
            raise CopyError(
                "The working copy of the agent above is not on this machine."
            )
        return origin

    def _make(self, run_id: UUID, copy: WorkingCopy, folder: Path) -> None:
        origin = self._origin(copy)
        # A worker that is lost in the middle leaves no copy that looks whole.
        unfinished = folder.with_name(f"{folder.name}.{uuid4().hex}")
        try:
            start = clone(origin, unfinished, branch_of(run_id, copy.owner), copy.owner)
            note = _Note(origin=copy.origin, start=start)
            self._note_file(copy.owner).write_text(note.model_dump_json())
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

    def _withdrawn(self, owner: UUID) -> Path | None:
        """Give a copy another name, so that no agent works in it any more.

        Return ``None`` when there is no copy. Raise ``CopyError`` when another
        copy that was made from this one still has to come back to it.
        """
        folder = self._of(owner)
        withdrawn = folder.with_name(f"{folder.name}.closing")
        if folder.is_dir():
            if any(self._is_made_from(owner, note) for note in self._notes()):
                raise CopyError("A copy that was made from this one is still there.")
            try:
                folder.rename(withdrawn)
            except OSError:
                raise CopyError("The working copy is in use.") from None
        return withdrawn if withdrawn.is_dir() else None

    def _notes(self) -> list[Path]:
        return [] if self._folder is None else list(self._folder.glob("*.json"))

    def _is_made_from(self, owner: UUID, note: Path) -> bool:
        try:
            return _Note.model_validate_json(note.read_bytes()).origin == owner
        except (OSError, ValueError):
            return False
