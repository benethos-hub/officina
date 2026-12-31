"""Make the workplaces of the agents and keep what was done in their working copies."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

from benethos_officina_common.messaging.events import (
    BranchLeftData,
    BranchStoredData,
    ThreadBranchData,
)
from benethos_officina_common.messaging.signs import Below
from benethos_officina_common.messaging.turns import BringIn, Remote, Source, Workplace
from benethos_officina_common.texts import MAX_NAMES
from benethos_officina_worker.copies.branches import (
    CommitGoneError,
    branch_of,
    clone,
    comes_along,
    commit_the_rest,
    give_branch,
    move_branch,
    name_start,
    stored_commit,
    unpack,
)
from benethos_officina_worker.copies.bringing_in import Brought, bring_in
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.from_below import not_held
from benethos_officina_worker.copies.git import (
    GitError,
    OnMachine,
    Repository,
)
from benethos_officina_worker.copies.hook import write_hook
from benethos_officina_worker.copies.notes import (
    Note,
    forget,
    read_note,
    write_note,
)
from benethos_officina_worker.copies.origin import SETTINGS, Origin, take_out
from benethos_officina_worker.copies.places import Places, box_of, container_of
from benethos_officina_worker.copies.reading import files_of, remove_files_of
from benethos_officina_worker.copies.remotes import place_of
from benethos_officina_worker.copies.repositories import Repositories, Start
from benethos_officina_worker.shared.below import remove
from benethos_officina_worker.shared.containers import (
    Box,
    ContainerError,
    Containers,
    Ended,
)
from benethos_officina_worker.shared.parts import (
    WORKING_COPY,
    PartGoneError,
    Parts,
)
from benethos_officina_worker.shared.signing_in import SignIn


class Copies:
    """The workplaces below one folder, with the working copies in them.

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
        self._places = Places(folder, containers)
        self._source = source

    def made_from(self, source: Source | None) -> Copies:
        """Return the same copies for a run that works on ``source``."""
        return Copies(self._repositories, self._folder, self.containers, source)

    @property
    def runs_commands(self) -> bool:
        """Whether an agent can get a workplace here and run commands in it."""
        return self._folder is not None and self.containers is not None

    @property
    def has_repositories(self) -> bool:
        return self._repositories.has_folder

    def names_of_repositories(self) -> Below | None:
        """Return the names of the repositories, as ``Repositories.names`` does."""
        return self._repositories.names()

    @property
    def folder(self) -> Path | None:
        """The folder of this machine in which the workers keep their copies."""
        return self._folder

    @property
    def remote_to_fetch(self) -> Remote | None:
        """The remote that is fetched before the run starts, if there is one."""
        source = self._source
        return None if source is None or source.commit is not None else source.remote

    def start(self, sign_in: SignIn | None = None) -> Start | None:
        """Look up where the run starts, unless that is known already.

        Return ``None`` for a run without a repository. Raise ``CopyError``.
        """
        source = self._source
        if source is None or source.commit is not None:
            return None
        return self._repositories.start_of(source, sign_in)

    def known_start(self, source: Source) -> tuple[Path, Start]:
        """Return where a run would start, as ``Repositories.known_start`` does."""
        return self._repositories.known_start(source)

    def started_at(self, commit: str) -> Copies:
        """Return the same copies for a run that starts at a commit."""
        if self._source is None:
            return self
        return self.made_from(self._source.model_copy(update={"commit": commit}))

    def for_reading(self, run_id: UUID) -> Path | None:
        """Return the files at the start, which an agent without a copy reads.

        Return ``None`` for a run without a repository. Raise ``CopyError``.
        """
        if self._source is None:
            return None
        folder = self._repositories.of(self._source)
        if self._source.commit is None:
            return folder
        commit = self._source.commit
        return files_of(run_id, self._places.below, folder, commit, self._place)

    @property
    def _place(self) -> str | None:
        """Where the branches of the remote lie in the repository of the run."""
        remote = None if self._source is None else self._source.remote
        return None if remote is None else place_of(remote.address)

    @property
    def _largest_file(self) -> int | None:
        return None if self._source is None else self._source.largest_file

    def bring_in(self, task: BringIn) -> Brought:
        """Bring a confirmed result into the branch that threads start from.

        Raise ``CopyError`` when the branch stays and nobody can say why.
        """
        folder = self._repositories.of(task.source)
        try:
            return bring_in(
                folder,
                task.commit,
                task.start_branch,
                with_files=task.with_files,
                joins=task.joins,
                in_doubt=task.in_doubt,
            )
        except GitError:
            raise CopyError("Git could not move the branch.") from None

    def remove_for_reading(self, run_id: UUID) -> None:
        """Remove the files that a run was given to read.

        Raise ``OSError`` when something is left over.
        """
        if self._folder is not None:
            remove_files_of(run_id, self._folder)

    def open(self, run_id: UUID, workplace: Workplace, *, new: bool) -> Parts:
        """Return the workplace with a copy, or raise ``CopyError``.

        ``new`` says that its owner did nothing yet. The workplace is then made when
        it is not there.
        """
        parts = self.parts_of(workplace)
        if parts.folder.is_dir():
            try:
                read_note(parts.folder)
            except (OSError, ValueError):
                raise CopyError(
                    "The workplace is closed, or an older worker has made it."
                ) from None
        elif new:
            self._make(run_id, workplace, parts.folder)
        else:
            raise CopyError("The workplace is not on this machine.")
        return parts

    def parts_of(self, workplace: Workplace) -> Parts:
        """Return the parts of a workplace, also when they are not there."""
        return Parts(self._places.of(workplace.owner), has_copy=workplace.has_copy)

    @property
    def containers(self) -> Containers | None:
        """What the commands in the copies run in. Without it none runs."""
        return self._places.containers

    @property
    def take_commands(self) -> bool:
        """Say whether commands can run in the copies."""
        return self.containers is not None

    async def command(
        self, workplace: Workplace, command: str, *, network: bool, within: float
    ) -> Ended:
        """Run a shell command in the sandbox, which sees nothing but the workplace.

        Raise ``CopyError`` or ``ContainerError`` when it does not run.
        """
        containers = self._places.with_containers()
        folder = await asyncio.to_thread(self._places.for_commands, workplace.owner)
        parts = Parts(folder, has_copy=workplace.has_copy)
        parts.make()
        box = box_of(workplace.owner, folder, parts.first, network=network)
        return await containers.command(box, command, within)

    def origin_in(
        self, workplace: Workplace, address: str, sign_in: SignIn | None
    ) -> Origin:
        """Return the remote for the commands that run in a copy."""
        folder = self._places.for_commands(workplace.owner)
        box = box_of(workplace.owner, folder, network=True)
        return Origin(self._places.with_containers(), box, address, sign_in)

    @property
    def repository(self) -> Path | None:
        """The folder that the copies are made from. No command of an agent ran there.

        Raise ``CopyError`` when this worker does not have it.
        """
        return None if self._source is None else self._repositories.of(self._source)

    @property
    def outside(self) -> Path:
        """A folder outside of every copy, in which Git can ask a remote."""
        return self._places.below

    def in_repository(self, workplace: Workplace, path: str, size: int) -> bool:
        """Say whether a file of a copy is in the repository or gets there at the end.

        ``path`` begins at the top of the copy. A file above the limit does not get
        there, and none does from a copy whose work does not count. When Git cannot say
        it, the answer is no. So it is for a file of a repository inside of the copy,
        which does get there.
        """
        if not workplace.keeps_work:
            return False
        if self._largest_file is not None and size > self._largest_file:
            return False
        try:
            return comes_along(self._places.at_work(workplace.owner), path)
        except (CopyError, GitError, PartGoneError):
            return False

    def not_merged(self, run_id: UUID, workplace: Workplace) -> list[str]:
        """Return the branches from below that the last commit of a copy does not hold.

        When Git cannot say it, there is none.
        """
        try:
            copy = self._places.at_work(workplace.owner)
            return list(not_held(copy, run_id, workplace.owner, "HEAD"))
        except (CopyError, GitError, PartGoneError):
            return []

    def store(self, run_id: UUID, workplace: Workplace) -> BranchStoredData | None:
        """Take the work in a copy into the repository that the copy came from.

        What is not committed is committed first. Return ``None`` when nothing was
        changed, when there is no copy or when its work does not count. From then on
        the workplace cannot be opened any more. Raise ``CopyError`` when the work stays
        where it is. To store it twice does no harm. The branch of the thread moves to
        work that came into the repository of the run.
        """
        folder = self._places.withdrawn(workplace.owner)
        if not workplace.has_copy or not workplace.keeps_work:
            return None
        branch = branch_of(run_id, workplace.owner)
        if folder is None:
            commit = self._stored_before(workplace, branch)
        else:
            origin = self._origin(workplace)
            try:
                note = read_note(self._places.of(workplace.owner))
                start = note.start or ""
                if note.container:
                    # What a command left running must not change the copy now.
                    containers = self._places.with_containers()
                    containers.remove(container_of(workplace.owner))
                    # A worker can be lost before it takes the credential out.
                    take_out(containers, box_of(workplace.owner, folder))
                work = self._places.repository(
                    workplace.owner, folder, contained=note.container
                )
                commit = commit_the_rest(work, folder, start, self._largest_file)
                if commit is not None:
                    packed = folder.with_suffix(".bundle")
                    branch = give_branch(work, origin, branch, commit, start, packed)
            except (ContainerError, GitError, PartGoneError, OSError, ValueError):
                raise CopyError("The work in the copy could not be stored.") from None
        if commit is None:
            return None
        thread = None
        if workplace.origin is None:
            thread = self._move_thread(workplace, branch)
        return BranchStoredData(
            branch=branch, commit=commit, origin=workplace.origin, thread=thread
        )

    def store_from_below(
        self, run_id: UUID, workplace: Workplace
    ) -> tuple[BranchLeftData, ...]:
        """Take the branches from below that are not merged along to the same place.

        The work in the copy itself is stored before. When that does not count, all of
        them are taken along. To do it twice does no harm. Raise ``CopyError`` when one
        of them stays where it is.
        """
        folder = self._places.withdrawn(workplace.owner)
        if folder is None or not workplace.has_copy:
            return ()
        try:
            note = read_note(self._places.of(workplace.owner))
            work = self._places.repository(
                workplace.owner, folder, contained=note.container
            )
            start = note.start or ""
            held_by = (start, "HEAD") if workplace.keeps_work else (start,)
            found = not_held(work, run_id, workplace.owner, *held_by)
            if not found:
                return ()
            origin, packed = self._origin(workplace), folder.with_suffix(".bundle")
            left = []
            for name, commit in list(found.items())[:MAX_NAMES]:
                given = f"refs/heads/{name}"
                there = give_branch(work, origin, name, commit, start, packed, given)
                left.append(
                    BranchLeftData(branch=there, commit=commit, origin=workplace.origin)
                )
            return tuple(left)
        except PartGoneError:
            return ()  # An agent whose work does not count can remove its copy.
        except (GitError, OSError, ValueError):
            raise CopyError("A branch from below could not be stored.") from None

    def _move_thread(self, workplace: Workplace, work: str) -> ThreadBranchData | None:
        """Move the branch of the thread to stored work, when the thread gets one."""
        if self._source is None or self._source.thread_branch is None:
            return None
        try:
            return move_branch(
                self._origin(workplace), self._source.thread_branch, work
            )
        except (CopyError, GitError):
            # The work itself is stored.
            return None

    def _stored_before(self, workplace: Workplace, branch: str) -> str | None:
        """Return the commit of a copy that is gone, or that was never made.

        A worker can be lost after it removed the copy and before it reported the
        branch.
        """
        try:
            return stored_commit(self._origin(workplace), branch)
        except (CopyError, GitError):
            return None

    def remove(self, workplace: Workplace) -> None:
        """Remove the workplace of a copy whose work is stored.

        One that is gone does no harm. Raise ``CopyError`` or ``OSError`` when
        something is left over.
        """
        folder = self._places.withdrawn(workplace.owner)
        containers = self._places.started_for(workplace.owner)
        name = container_of(workplace.owner)
        # What is left of a copy must not look like one whose work is not stored.
        removed = self._places.of(workplace.owner).with_suffix(".removed")
        if folder is not None:
            if containers is not None:
                with suppress(ContainerError):
                    # A command can close a folder. Only a link stays unopened.
                    containers.run(Box(name, folder), "chmod", "-R", "u+rwX", ".")
            folder.rename(removed)
        if containers is not None:
            # After a stop another worker can still be at work in the copy. It starts
            # no container on a folder that is gone, so they go after the folder.
            try:
                containers.remove(name)
            except ContainerError as error:
                raise CopyError(str(error)) from None
        self.let_go(workplace)
        if removed.exists():
            remove_folder(removed)

    def give_up(self, workplace: Workplace) -> Path | None:
        """Leave the workplace of a copy that cannot be closed and let it go.

        Return the folder in which it stays, if there is one. A worker that has no
        folder for workplaces cannot say so and raises ``CopyError``.
        """
        if self.containers is not None:
            with suppress(ContainerError):
                self.containers.remove(container_of(workplace.owner))
        with suppress(OSError):
            self.let_go(workplace)
        folder = self._places.of(workplace.owner)
        names = (folder.name, f"{folder.name}.closing", f"{folder.name}.removed")
        places = [folder.with_name(name) for name in names]
        kept = next((one for one in places if one.is_dir()), None)
        if kept is not None:
            # No container could be started, or the credential would be out.
            with suppress(OSError, PartGoneError):
                copy = Parts(kept).working_copy
                # A command can have put a link in the place of the folder .git.
                remove(copy, copy / ".git" / SETTINGS)
        return kept

    def let_go(self, workplace: Workplace) -> None:
        """Forget a copy. Its folder stays, and it holds back no other one."""
        forget(self._places.of(workplace.owner))

    @property
    def _repository(self) -> Path:
        """The repository of the run. Raise ``CopyError`` when it has none."""
        if self._source is None:
            raise CopyError("The run has no repository to make a working copy from.")
        return self._repositories.of(self._source)

    def _origin(self, workplace: Workplace) -> Repository:
        """Return the repository that a copy is made from, or raise ``CopyError``."""
        if workplace.origin is None:
            return OnMachine(self._repository)
        try:
            return self._places.at_work(workplace.origin)
        except PartGoneError:
            raise CopyError(
                "The working copy of the agent above is not on this machine."
            ) from None

    def _make(self, run_id: UUID, workplace: Workplace, folder: Path) -> None:
        # A worker that is lost in the middle leaves no workplace that looks whole.
        unfinished = folder.with_name(f"{folder.name}.{uuid4().hex}")
        try:
            unfinished.mkdir()
            Parts(unfinished).make()
            start = None
            if workplace.has_copy:
                start = self._clone(run_id, workplace, unfinished / WORKING_COPY)
                write_hook(unfinished / WORKING_COPY, self._largest_file)
            note = Note(
                has_copy=workplace.has_copy, origin=workplace.origin, start=start
            )
            write_note(folder, note)
            unfinished.rename(folder)
        except CommitGoneError as error:
            raise CopyError(str(error)) from None
        except GitError:
            raise CopyError(
                "No working copy could be made. The project needs a Git repository"
                " with a commit."
            ) from None
        except OSError:
            # Another worker can have been faster with the same workplace.
            if not folder.is_dir():
                raise CopyError("No workplace could be made.") from None
        finally:
            if unfinished.exists():
                remove_folder(unfinished)

    def _clone(self, run_id: UUID, workplace: Workplace, folder: Path) -> str:
        """Make the copy in a new workplace and return its first commit."""
        branch, owner = branch_of(run_id, workplace.owner), workplace.owner
        if workplace.origin is not None:
            return unpack(self._origin(workplace), folder, branch, owner)
        source = self._repository
        of_run = None if self._source is None else self._source.commit
        start = workplace.start or of_run
        begins = clone(source, folder, branch, owner, start, self._place)
        if self._source is not None and self._source.remote is None:
            name_start(source, folder, self._source.start_branch)
        return begins
