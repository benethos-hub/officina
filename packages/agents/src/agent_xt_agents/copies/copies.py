"""Make the workplaces of the agents and keep what was done in their working copies."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel

from agent_xt_agents.copies.branches import (
    CommitGoneError,
    branch_of,
    clone,
    commit_the_rest,
    give_branch,
    move_branch,
    stored_commit,
    unpack,
)
from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.copies.folders import remove_folder
from agent_xt_agents.copies.git import GitError, InContainer, OnMachine, Repository
from agent_xt_agents.copies.origin import SETTINGS, Origin, take_out
from agent_xt_agents.copies.reading import files_of, remove_files_of
from agent_xt_agents.copies.remotes import branches_at, place_of
from agent_xt_agents.copies.repositories import Repositories, Start
from agent_xt_agents.shared.containers import Box, ContainerError, Containers, Ended
from agent_xt_agents.shared.parts import WORKING_COPY, PartGoneError, Parts
from agent_xt_agents.shared.signing_in import SignIn
from agent_xt_common.messaging.events import BranchStoredData, ThreadBranchData
from agent_xt_common.messaging.turns import Remote, Source, WorkingCopy


class _Note(BaseModel):
    """What the worker writes down beside a workplace when it makes it."""

    # Whether the workplace holds a working copy. The note of an older worker lacks
    # this, and such a copy lies elsewhere. It is not opened.
    has_copy: bool
    # The owner of the copy that it was made from.
    origin: UUID | None
    # The commit with which it began.
    start: str
    # Whether a container was started for it. Its commands can leave something
    # behind that Git runs, so Git runs in a container from then on.
    container: bool = False


def _container_of(owner: UUID) -> str:
    return f"agent-xt-{owner.hex}"


def _box(owner: UUID, folder: Path, *, network: bool = False) -> Box:
    """Return the container of a workplace. What runs there begins in the copy."""
    return Box(_container_of(owner), folder, network, WORKING_COPY)


class Copies:
    """The workplaces below one folder, each with a working copy.

    ``repositories`` finds what a copy is made from. ``source`` says which
    repository that is. The workers of one machine share all folders. Without
    ``containers`` no command runs in a copy.
    """

    def __init__(
        self,
        repositories: Repositories,
        folder: Path | None,
        containers: Containers | None = None,
        source: Source | None = None,
    ) -> None:
        self._repositories = repositories
        self._folder = folder
        self._containers = containers
        self._source = source

    def made_from(self, source: Source | None) -> Copies:
        """Return the same copies for a run that works on ``source``."""
        return Copies(self._repositories, self._folder, self._containers, source)

    @property
    def remote_to_fetch(self) -> Remote | None:
        """The remote that is fetched before the run starts, if there is one."""
        source = self._source
        return None if source is None or source.commit is not None else source.remote

    def start(self, sign_in: SignIn | None = None) -> Start | None:
        """Look up where the run starts, unless that is known already.

        Return ``None`` for a run without a project. Raise ``CopyError``.
        """
        source = self._source
        if source is None or source.commit is not None:
            return None
        return self._repositories.start_of(source, sign_in)

    def started_at(self, commit: str) -> Copies:
        """Return the same copies for a run that starts at a commit."""
        if self._source is None:
            return self
        return self.made_from(self._source.model_copy(update={"commit": commit}))

    def for_reading(self, run_id: UUID) -> Path:
        """Return what an agent without a copy reads, or raise ``CopyError``.

        A run in a project gets the files at its start. Without a project it is
        the folder of the worker, as a person left it.
        """
        folder = self._repositories.of(self._source)
        if self._source is None or self._source.commit is None:
            return folder
        commit = self._source.commit
        return files_of(run_id, self._below(), folder, commit, self._place)

    @property
    def _place(self) -> str | None:
        """Where the branches of the remote lie in the repository of the run."""
        remote = None if self._source is None else self._source.remote
        return None if remote is None else place_of(remote.address)

    def remove_for_reading(self, run_id: UUID) -> None:
        """Remove the files that a run was given to read.

        Raise ``OSError`` when something is left over.
        """
        if self._folder is not None:
            remove_files_of(run_id, self._folder)

    def open(self, run_id: UUID, copy: WorkingCopy, *, new: bool) -> Parts:
        """Return the workplace with a copy, or raise ``CopyError``.

        ``new`` says that its owner did nothing yet. The workplace is then made when
        it is not there.
        """
        folder = self._of(copy.owner)
        if folder.is_dir():
            try:
                self._note(copy.owner)
            except (OSError, ValueError):
                raise CopyError(
                    "The workplace is closed, or an older worker has made it."
                ) from None
            return Parts(folder)
        if not new:
            raise CopyError("The working copy is not on this machine.")
        self._make(run_id, copy, folder)
        return Parts(folder)

    @property
    def take_commands(self) -> bool:
        """Say whether commands can run in the copies."""
        return self._containers is not None

    async def command(
        self, copy: WorkingCopy, command: str, *, network: bool, within: float
    ) -> Ended:
        """Run a shell command in a container that sees nothing but the workplace.

        Raise ``CopyError`` or ``ContainerError`` when it does not run.
        """
        containers = self._with_containers()
        folder = await asyncio.to_thread(self._for_commands, copy.owner)
        Parts(folder).make()
        box = _box(copy.owner, folder, network=network)
        return await containers.command(box, command, within)

    def origin_in(
        self, copy: WorkingCopy, address: str, sign_in: SignIn | None
    ) -> Origin:
        """Return the remote for the commands that run in a copy."""
        folder = self._for_commands(copy.owner)
        box = _box(copy.owner, folder, network=True)
        return Origin(self._with_containers(), box, address, sign_in)

    def branches_at(self, address: str, sign_in: SignIn | None) -> dict[str, str]:
        """Ask a remote for its branches, outside of every copy."""
        return branches_at(self._below(), address, sign_in)

    def _for_commands(self, owner: UUID) -> Path:
        """Note that commands run in a workplace and return its folder."""
        folder = self._of(owner)
        try:
            note = self._note(owner)
            if not note.container:
                self._write_note(owner, note.model_copy(update={"container": True}))
        except (OSError, ValueError):
            raise CopyError("The working copy is closed.") from None
        # Whoever closes the workplace renames it first and then reads the note.
        if not folder.is_dir():
            raise CopyError("The working copy is closed.")
        return folder

    def store(self, run_id: UUID, copy: WorkingCopy) -> BranchStoredData | None:
        """Take the work in a copy into the repository that the copy came from.

        What is not committed is committed first. Return ``None`` when nothing was
        changed. From then on the workplace cannot be opened any more. Raise
        ``CopyError`` when the work stays where it is. To store it twice does no
        harm. The branch of the thread moves to work that came into the
        repository of the run.
        """
        branch, folder = branch_of(run_id, copy.owner), self._withdrawn(copy.owner)
        if folder is None:
            commit = self._stored_before(copy, branch)
        else:
            origin = self._origin(copy)
            try:
                note = self._note(copy.owner)
                if note.container:
                    # What a command left running must not change the copy now.
                    containers = self._with_containers()
                    containers.remove(_container_of(copy.owner))
                    # A worker can be lost before it takes the credential out.
                    take_out(containers, _box(copy.owner, folder))
                work = self._repository(copy.owner, folder, contained=note.container)
                commit = commit_the_rest(work, note.start)
                if commit is not None:
                    packed = folder.with_suffix(".bundle")
                    branch = give_branch(
                        work, origin, branch, commit, note.start, packed
                    )
            except (
                *(ContainerError, GitError, PartGoneError),
                *(OSError, ValueError),
            ):
                raise CopyError("The work in the copy could not be stored.") from None
        if commit is None:
            return None
        thread = None if copy.origin is not None else self._move_thread(copy, branch)
        return BranchStoredData(
            branch=branch, commit=commit, origin=copy.origin, thread=thread
        )

    def _move_thread(self, copy: WorkingCopy, work: str) -> ThreadBranchData | None:
        """Move the branch of the thread to stored work, when the thread gets one."""
        if self._source is None or self._source.thread_branch is None:
            return None
        try:
            return move_branch(self._origin(copy), self._source.thread_branch, work)
        except (CopyError, GitError):
            # The work itself is stored.
            return None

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
        """Remove the workplace of a copy whose work is stored.

        One that is gone does no harm.

        Raise ``CopyError`` or ``OSError`` when something is left over.
        """
        folder = self._withdrawn(copy.owner)
        if folder is not None:
            self._remove_containers(copy.owner, folder)
        # What is left of a copy must not look like one whose work is not stored.
        removed = self._of(copy.owner).with_suffix(".removed")
        if folder is not None:
            folder.rename(removed)
        self.let_go(copy)
        if removed.exists():
            remove_folder(removed)

    def _remove_containers(self, owner: UUID, folder: Path) -> None:
        try:
            if not self._note(owner).container:
                return
        except (OSError, ValueError):
            return  # The copy was let go.
        containers, name = self._with_containers(), _container_of(owner)
        try:
            with suppress(ContainerError):
                # A command can close a folder. Only a link stays unopened.
                containers.run(Box(name, folder), "chmod", "-R", "u+rwX", ".")
            containers.remove(name)
        except ContainerError as error:
            raise CopyError(str(error)) from None

    def give_up(self, copy: WorkingCopy) -> Path | None:
        """Leave the workplace of a copy that cannot be closed and let it go.

        Return the folder in which it stays, if there is one.
        """
        if self._containers is not None:
            with suppress(ContainerError):
                self._containers.remove(_container_of(copy.owner))
        self.let_go(copy)
        folder = self._of(copy.owner)
        names = (folder.name, f"{folder.name}.closing", f"{folder.name}.removed")
        places = [folder.with_name(name) for name in names]
        kept = next((one for one in places if one.is_dir()), None)
        if kept is not None:
            # No container could be started, or the credential would be out.
            with suppress(OSError, PartGoneError):
                (Parts(kept).working_copy / ".git" / SETTINGS).unlink(missing_ok=True)
        return kept

    def let_go(self, copy: WorkingCopy) -> None:
        """Forget a copy. Its folder stays, and it holds back no other one."""
        self._note_file(copy.owner).unlink(missing_ok=True)

    def _of(self, owner: UUID) -> Path:
        return self._below() / str(owner)

    def _below(self) -> Path:
        if self._folder is None:
            raise CopyError("This worker has no folder for working copies.")
        return self._folder

    def _note_file(self, owner: UUID) -> Path:
        return self._of(owner).with_suffix(".json")

    def _note(self, owner: UUID) -> _Note:
        return _Note.model_validate_json(self._note_file(owner).read_bytes())

    def _write_note(self, owner: UUID, note: _Note) -> None:
        file = self._note_file(owner)
        # A worker that is lost in the middle leaves the old note.
        new = file.with_suffix(f".{uuid4().hex}")
        new.write_text(note.model_dump_json())
        new.replace(file)

    def _with_containers(self) -> Containers:
        if self._containers is None:
            raise CopyError("This worker cannot start a container.")
        return self._containers

    def _origin(self, copy: WorkingCopy) -> Repository:
        """Return the repository that a copy is made from."""
        if copy.origin is None:
            return OnMachine(self._repositories.of(self._source))
        folder = self._of(copy.origin)
        if self._containers is not None:
            # Another agent can run a command in it at the same time.
            folder = self._for_commands(copy.origin)
            return self._repository(copy.origin, folder, contained=True)
        try:
            contained = self._note(copy.origin).container
        except (OSError, ValueError):
            contained = False
        if not folder.is_dir():
            raise CopyError(
                "The working copy of the agent above is not on this machine."
            )
        return self._repository(copy.origin, folder, contained=contained)

    def _repository(self, owner: UUID, folder: Path, *, contained: bool) -> Repository:
        """Return the copy in a workplace. Raise ``PartGoneError`` without one."""
        copy = Parts(folder).working_copy
        if not contained:
            return OnMachine(copy)
        return InContainer(self._with_containers(), _box(owner, folder))

    def _make(self, run_id: UUID, copy: WorkingCopy, folder: Path) -> None:
        origin = self._origin(copy)
        # A worker that is lost in the middle leaves no workplace that looks whole.
        unfinished = folder.with_name(f"{folder.name}.{uuid4().hex}")
        target = unfinished / WORKING_COPY
        try:
            unfinished.mkdir()
            Parts(unfinished).make()
            branch = branch_of(run_id, copy.owner)
            if copy.origin is None:
                source = self._repositories.of(self._source)
                of_run = None if self._source is None else self._source.commit
                start = clone(
                    source,
                    target,
                    branch,
                    copy.owner,
                    copy.start or of_run,
                    self._place,
                )
            else:
                start = unpack(origin, target, branch, copy.owner)
            note = _Note(has_copy=True, origin=copy.origin, start=start)
            self._write_note(copy.owner, note)
            unfinished.rename(folder)
        except CommitGoneError as error:
            raise CopyError(str(error)) from None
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
        """Give a workplace another name, so that no agent works in it any more.

        Return ``None`` when there is none. Raise ``CopyError`` when another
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
