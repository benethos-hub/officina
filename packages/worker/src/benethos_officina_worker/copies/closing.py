"""Keep the work of a working copy, and remove or give up its workplace."""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

from benethos_officina_common.messaging.event_data import (
    BranchLeftData,
    BranchStoredData,
    ThreadBranchData,
)
from benethos_officina_common.messaging.turns import Source, Workplace
from benethos_officina_common.texts import MAX_BRANCHES_LEFT
from benethos_officina_worker.copies.branches import (
    branch_of,
    commit_the_rest,
    give_branch,
    move_branch,
    stored_commit,
)
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder, remove_locks
from benethos_officina_worker.copies.from_below import not_held
from benethos_officina_worker.copies.git import GitError, Repository
from benethos_officina_worker.copies.notes import forget, read_note, write_note
from benethos_officina_worker.copies.origin import SETTINGS, take_out
from benethos_officina_worker.copies.places import Places, box_of, container_of
from benethos_officina_worker.shared.below import move, remove
from benethos_officina_worker.shared.containers import Box, ContainerError
from benethos_officina_worker.shared.parts import WORKING_COPY, PartGoneError, Parts

# The name that the folder ``.git`` gets in a workplace that is given up.
PUT_AWAY = "git-of-the-agent"

_log = logging.getLogger(__name__)


class Closing:
    """What happens to the workplaces of one run when their owners are at their end.

    ``origin`` finds the repository that a copy is made from, or raises ``CopyError``.
    """

    def __init__(
        self,
        places: Places,
        origin: Callable[[Workplace], Repository],
        source: Source | None,
    ) -> None:
        self._places = places
        self._origin = origin
        self._source = source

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
        largest = None if self._source is None else self._source.largest_file
        if folder is None:
            commit = self._stored_before(workplace, branch)
        else:
            origin = self._origin(workplace)
            try:
                note = read_note(self._places.of(workplace.owner))
                start = note.start or ""
                if note.container or self._places.containers is not None:
                    # What a command left running must not change the copy now.
                    containers = self._places.with_containers()
                    containers.remove(container_of(workplace.owner))
                    # A worker can be lost before it takes the credential out.
                    take_out(containers, box_of(workplace.owner, folder))
                remove_locks(Parts(folder).working_copy)
                work = self._places.repository(
                    workplace.owner, folder, contained=note.container
                )
                commit = commit_the_rest(work, folder, start, largest)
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
        them are taken along. To do it twice does no harm, also when the copy is gone by
        then. Raise ``CopyError`` when one of them stays where it is. When there are
        more than a message can name, all of them stay.
        """
        folder = self._places.withdrawn(workplace.owner)
        if folder is None or not workplace.has_copy:
            return self.taken_along(workplace)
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
            if len(found) > MAX_BRANCHES_LEFT:
                raise CopyError(f"{len(found)} branches from below are too many.")
            origin, packed = self._origin(workplace), folder.with_suffix(".bundle")
            left: list[BranchLeftData] = []
            try:
                for name, commit in found.items():
                    given = f"refs/heads/{name}"
                    there = give_branch(
                        work, origin, name, commit, start, packed, given
                    )
                    one = BranchLeftData(
                        branch=there, commit=commit, origin=workplace.origin
                    )
                    left.append(one)
            finally:
                # The next attempt can find no copy. It names them all the same.
                taken = note.model_copy(update={"left": tuple(left)})
                write_note(self._places.of(workplace.owner), taken)
            return tuple(left)
        except PartGoneError:
            return ()  # An agent whose work does not count can remove its copy.
        except (GitError, OSError, ValueError):
            raise CopyError("A branch from below could not be stored.") from None

    def taken_along(self, workplace: Workplace) -> tuple[BranchLeftData, ...]:
        """Return the branches from below that an attempt took along."""
        try:
            return read_note(self._places.of(workplace.owner)).left
        except (OSError, ValueError):
            return ()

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

    def remove(self, workplace: Workplace, *, reported: bool) -> None:
        """Remove the workplace of a copy whose work is stored.

        One that is gone does no harm. Raise ``CopyError`` or ``OSError`` when
        something is left over. ``reported`` says that the server knows all that was
        stored. Without it the branches from below stay noted until the copy is let go.
        """
        folder = self._places.withdrawn(workplace.owner)
        containers = self._places.started_for(workplace.owner)
        name = container_of(workplace.owner)
        removed = self._removed(workplace.owner)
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
        if reported or not self.taken_along(workplace):
            self.let_go(workplace)
        else:
            place = self._places.of(workplace.owner)
            # From now on it holds back no other copy.
            write_note(place, read_note(place).model_copy(update={"origin": None}))
        if removed.exists():
            remove_folder(removed)

    def give_up(self, workplace: Workplace) -> Path | None:
        """Leave the workplace of a copy that cannot be closed and let it go.

        Return the folder in which work stays, if there is one. Where commands can have
        run, Git finds no repository in it any more. A worker that has no folder for
        workplaces cannot say so and raises ``CopyError``.
        """
        untouched = self._places.untouched(workplace.owner)
        if self._places.containers is not None:
            with suppress(ContainerError):
                self._places.containers.remove(container_of(workplace.owner))
        with suppress(OSError):
            self.let_go(workplace)
        folder = self._places.of(workplace.owner)
        removed = self._removed(workplace.owner)
        places = (folder, folder.with_suffix(".closing"), removed)
        left = next((one for one in places if one.is_dir()), None)
        if left is not None:
            # No container could be started, or the credential would be out.
            with suppress(OSError, PartGoneError):
                copy = Parts(left).working_copy
                # A command can have put a link in the place of the folder .git.
                remove(copy, copy / ".git" / SETTINGS)
            if not untouched:
                _put_git_away(left)
        if left == removed:
            # It holds nothing that a removal that goes well would have kept. The work
            # is stored by then, or does not count.
            _log.warning("The folder %s is left over.", removed)
            return None
        return left

    def _removed(self, owner: UUID) -> Path:
        # What is left of a copy must not look like one whose work is not stored.
        return self._places.of(owner).with_suffix(".removed")

    def let_go(self, workplace: Workplace) -> None:
        """Forget a copy. Its folder stays, and it holds back no other one."""
        forget(self._places.of(workplace.owner))


def _put_git_away(kept: Path) -> None:
    """Give the folders ``.git`` of a workplace a name that Git does not look for.

    A person can call Git in the workplace. It would run the programs that the settings
    of an agent name.
    """
    for folder in (kept, kept / WORKING_COPY):
        away = folder / PUT_AWAY
        if away.is_symlink() or away.exists():
            away = folder / f"{PUT_AWAY}-{uuid4().hex}"
        with suppress(OSError):
            move(kept.parent, folder / ".git", away)
