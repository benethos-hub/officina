"""Make and open the workplaces of the agents, with their working copies."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from uuid import UUID, uuid4

from benethos_officina_common.messaging.events import (
    BranchLeftData,
    BranchStoredData,
)
from benethos_officina_common.messaging.packs import StatesToChoose, WantedState
from benethos_officina_common.messaging.signs import Below
from benethos_officina_common.messaging.turns import BringIn, Remote, Source, Workplace
from benethos_officina_worker.copies.branches import (
    CommitGoneError,
    branch_of,
    clone,
    comes_along,
    name_start,
    unpack,
)
from benethos_officina_worker.copies.bringing_in import Brought, bring_in
from benethos_officina_worker.copies.closing import Closing
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.from_below import not_held
from benethos_officina_worker.copies.git import (
    GitError,
    OnMachine,
    Repository,
)
from benethos_officina_worker.copies.hook import write_hook
from benethos_officina_worker.copies.instructions import (
    InstructionsFound,
    instructions_at,
)
from benethos_officina_worker.copies.notes import (
    Note,
    read_note,
    write_note,
)
from benethos_officina_worker.copies.origin import Origin
from benethos_officina_worker.copies.places import Places, box_of, container_of
from benethos_officina_worker.copies.reading import files_of, remove_files_of
from benethos_officina_worker.copies.remotes import place_of
from benethos_officina_worker.copies.repositories import Repositories, Start
from benethos_officina_worker.shared.containers import (
    Containers,
    Ended,
)
from benethos_officina_worker.shared.parts import (
    WORKING_COPY,
    PartGoneError,
    Parts,
)
from benethos_officina_worker.shared.signing_in import SignIn

# A command starts only when the disk of the workplaces has so many bytes left. A single
# file can take as many.
_LEAST_FREE = 2_000_000_000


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
        self._closing = Closing(self._places, self._origin, source)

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

    def states(self, source: Source) -> StatesToChoose:
        """Return what can be chosen, as ``Repositories.states`` does."""
        return self._repositories.states(source)

    def chosen(self, source: Source, wanted: WantedState) -> tuple[Path, Start]:
        """Return the state that a person chose, as ``Repositories.chosen`` does."""
        return self._repositories.chosen(source, wanted)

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

    def instructions(self) -> InstructionsFound | None:
        """Return the instructions that the repository holds at the start of the run.

        They come from the repository itself. An agent can have changed the file in its
        copy, and no command of an agent ever ran there. Raise ``CopyError``.
        """
        if self._source is None or self._source.commit is None:
            return None
        repository = OnMachine(self._repositories.of(self._source))
        try:
            return instructions_at(repository, self._source.commit)
        except GitError:
            raise CopyError("Git could not read the instructions.") from None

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
                raise CopyError("The workplace is closed.") from None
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

    async def command(
        self, workplace: Workplace, command: str, *, network: bool, within: float
    ) -> Ended:
        """Run a shell command in the sandbox, which sees nothing but the workplace.

        Raise ``CopyError`` or ``ContainerError`` when it does not run.
        """
        containers = self._places.with_containers()
        folder = await asyncio.to_thread(self._places.for_commands, workplace.owner)
        if shutil.disk_usage(folder).free < _LEAST_FREE:
            # All workplaces lie on this disk, and other programs can need it too.
            raise CopyError("The disk of the worker is nearly full.")
        parts = Parts(folder, has_copy=workplace.has_copy)
        parts.make()
        box = box_of(workplace.owner, folder, parts.first, network=network)
        return await containers.command(box, command, within)

    def end_commands(self, workplace: Workplace) -> None:
        """End what still runs in the sandbox of a workplace.

        The next command starts the sandbox anew. Do nothing on a worker that runs no
        commands. Raise ``ContainerError`` when the sandbox could not be removed.
        """
        if self.containers is not None:
            self.containers.remove(container_of(workplace.owner))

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
        """Do as ``Closing.store`` says."""
        return self._closing.store(run_id, workplace)

    def store_from_below(
        self, run_id: UUID, workplace: Workplace
    ) -> tuple[BranchLeftData, ...]:
        """Do as ``Closing.store_from_below`` says."""
        return self._closing.store_from_below(run_id, workplace)

    def is_closing(self, workplace: Workplace, *, or_gone: bool) -> bool:
        """Say whether a workplace is there and cannot be opened any more.

        With ``or_gone`` one that is not there any more counts too.
        """
        if self._places.is_withdrawn(workplace.owner):
            return True
        return or_gone and not self.parts_of(workplace).folder.is_dir()

    def taken_along(self, workplace: Workplace) -> tuple[BranchLeftData, ...]:
        """Do as ``Closing.taken_along`` says."""
        return self._closing.taken_along(workplace)

    def remove(self, workplace: Workplace, *, reported: bool = True) -> None:
        """Do as ``Closing.remove`` says."""
        self._closing.remove(workplace, reported=reported)

    def give_up(self, workplace: Workplace) -> Path | None:
        """Do as ``Closing.give_up`` says."""
        return self._closing.give_up(workplace)

    def let_go(self, workplace: Workplace) -> None:
        """Do as ``Closing.let_go`` says."""
        self._closing.let_go(workplace)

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
                has_copy=workplace.has_copy,
                origin=workplace.origin,
                start=start,
                # A faster worker can have run commands in the workplace already.
                container=self._places.had_commands(workplace.owner),
            )
            write_note(folder, note)
            unfinished.rename(folder)
        except CommitGoneError as error:
            raise CopyError(str(error)) from None
        except GitError as error:
            reason = "The project needs a Git repository with a commit."
            if error.is_about("fsck error"):
                reason = (
                    "Git refused a part of the history of the project. The log of the"
                    " worker names it."
                )
            raise CopyError(f"No working copy could be made. {reason}") from None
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
