"""Where an agent works during a turn, and what it leaves there."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import ParamSpec, TypeVar
from uuid import UUID

from benethos_officina_common.messaging.console import Papers
from benethos_officina_common.messaging.event_data import (
    BranchLeftData,
    BranchStoredData,
)
from benethos_officina_common.messaging.requests_to_merge import Requested
from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.repositories import Start
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.containers import ContainerError
from benethos_officina_worker.shared.folders import Folders
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.surroundings import (
    Commands,
    ProjectFiles,
    Skills,
    Surroundings,
    Web,
)
from benethos_officina_worker.turns.from_repository import in_words
from benethos_officina_worker.turns.remote import RemoteOfAgent, SignIns

T = TypeVar("T")
P = ParamSpec("P")

# Says where a run starts and returns the commit that is kept.
KeepStart = Callable[[Start], Awaitable[str]]
# Opens a request to merge with a text and says what became of it.
AskToMerge = Callable[[str], Awaitable[tuple[Requested, str]]]

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkplaceOfAgent:
    """The workplace in which an agent works."""

    workplace: Workplace
    # Whether it was made for this agent, and not for one above it.
    own: bool
    # Whether the agent did nothing yet.
    new: bool
    # Whether the worker of its last turn was lost or stopped in the middle of it.
    broken_off: bool = False
    # The folder in the part temp for what the tools write for it. Missing when the
    # workplace is its own.
    temp_folder: str | None = None


class Making:
    """Makes the place of an agent in a thread, which goes on when its turn is over.

    A worker that is done with the turn can see here whether the thread is too.
    """

    def __init__(self) -> None:
        self._thread: asyncio.Task[object] | None = None

    async def place(self, make: Callable[P, T], *given: P.args, **named: P.kwargs) -> T:
        """Return what ``make`` returns. It runs in a thread."""
        thread = asyncio.create_task(asyncio.to_thread(make, *given, **named))
        # Nobody may be left to hear what went wrong in it.
        thread.add_done_callback(lambda done: done.cancelled() or done.exception())
        self._thread = thread
        return await asyncio.shield(thread)

    @property
    def goes_on(self) -> bool:
        return self._thread is not None and not self._thread.done()

    async def ended(self) -> None:
        """Wait until the thread is done, whatever became of the place."""
        if self._thread is not None:
            await asyncio.gather(self._thread, return_exceptions=True)


class PlaceOfAgent:
    """What an agent only reads, or its workplace.

    ``keep_start`` tells the server where the run starts and returns the commit
    that holds for all its agents. ``sign_ins`` gives what signs in at the remote of
    the project, and ``remote`` is that remote for the commands of the agent. ``papers``
    is what a coordinator reads of the files. ``files`` are those of the project,
    ``folders`` read the source code behind its links, and ``skills`` are those that
    the agent may use. ``reader`` opens the documents among the files. ``making`` shows
    the worker whether the place is still being made. An agent without a workplace gets
    no working directory when the run has no repository.
    """

    def __init__(
        self,
        copies: Copies,
        run_id: UUID,
        tree: Tree,
        *,
        workplace: WorkplaceOfAgent | None = None,
        commands: Commands | None = None,
        keep_start: KeepStart | None = None,
        web: Web | None = None,
        papers: Papers | None = None,
        sign_ins: SignIns | None = None,
        remote: RemoteOfAgent | None = None,
        files: ProjectFiles | None = None,
        folders: Folders | None = None,
        skills: Skills | None = None,
        reader: Reader | None = None,
        ask_to_merge: AskToMerge | None = None,
        making: Making | None = None,
    ) -> None:
        self._copies = copies
        self._run_id = run_id
        self._keep_start = keep_start
        self._tree = tree
        self._workplace = workplace
        self._commands = commands
        self._web = web
        self._papers = papers
        self._sign_ins = sign_ins
        self._remote = remote
        self._files = files
        self._folders = folders
        self._skills = skills
        self._reader = reader
        self._ask_to_merge = ask_to_merge
        self._making = making or Making()

    async def open(self, *, closed: bool = False) -> Surroundings:
        """Return what the tools of the agent work on, or raise ``CopyError``.

        ``closed`` is what ``was_closed`` said.
        """
        remote, sign_in = self._copies.remote_to_fetch, None
        if remote is not None and self._sign_ins is not None:
            sign_in = await self._sign_ins.ask(remote.address, "fetch")
        start = await asyncio.to_thread(self._copies.start, sign_in)
        if start is not None and self._keep_start is not None:
            self._copies = self._copies.started_at(await self._keep_start(start))
        one = self._workplace
        if one is not None and closed:
            # The agent was at its end. What it ends with needs no workplace.
            return replace(self._around(None), ask_to_merge=self._ask_to_merge)
        # A clone of a large repository takes a while.
        if one is None:
            folder = await self._making.place(self._copies.for_reading, self._run_id)
            return self._around(folder)
        parts = await self._making.place(
            self._copies.open, self._run_id, one.workplace, new=one.own and one.new
        )
        if one.own and one.broken_off:
            await self._end_commands(one.workplace)
        if self._remote is not None:
            await self._remote.begin()
        in_repository = not_merged = None
        if one.workplace.has_copy:
            in_repository = partial(self._copies.in_repository, one.workplace)
        if one.workplace.has_copy and one.workplace.keeps_work and one.own:
            not_merged = partial(self._copies.not_merged, self._run_id, one.workplace)
        return replace(
            self._around(parts),
            commands=self._commands,
            from_repository=await self._from_repository(one.workplace),
            in_repository=in_repository,
            not_merged=not_merged,
            strike=None if self._remote is None else self._remote.strike,
            holds=None if self._remote is None else self._remote.holds,
            ask_to_merge=self._ask_to_merge,
            temp_folder=one.temp_folder,
        )

    async def _from_repository(self, workplace: Workplace) -> str | None:
        """Return what the repository says to an agent that works in a copy of it."""
        if not workplace.has_copy:
            return None
        try:
            found = await asyncio.to_thread(self._copies.instructions)
        except CopyError as error:
            _log.warning(
                "An agent works without the instructions of its repository. %s", error
            )
            return None
        if found is None:
            return None
        text = in_words(found)
        return text if self._remote is None else self._remote.strike(text)

    def _around(self, place: Path | Parts | None) -> Surroundings:
        """Return what every agent works with, with a workplace or without one."""
        return Surroundings(
            place,
            self._tree,
            web=self._web,
            files=self._files,
            folders=self._folders,
            skills=self._skills,
            reader=self._reader,
            papers=self._papers,
        )

    async def _end_commands(self, workplace: Workplace) -> None:
        """End a command of the last turn, since the agent makes that call again."""
        try:
            await asyncio.to_thread(self._copies.end_commands, workplace)
        except ContainerError as error:
            _log.warning("A command of the last turn can still run. %s", error)

    async def was_closed(self, *, had_ended: bool) -> bool:
        """Say whether the work in a workplace of its own was being stored before.

        ``had_ended`` says that the last answer of the agent ended its run. A workplace
        that is gone was then removed after its work was stored.
        """
        one = self._workplace
        if one is None or not one.own:
            return False
        return await asyncio.to_thread(
            self._copies.is_closing, one.workplace, or_gone=had_ended
        )

    async def close(self) -> None:
        """Take out of the copy what was there for this turn alone."""
        if self._remote is not None:
            await self._remote.end()

    async def store_work(self) -> BranchStoredData | None:
        """Store what an agent did in a copy of its own, once it has finished.

        Return ``None`` when there is nothing to store.
        """
        return await self._stored(self._copies.store, None)

    async def store_from_below(self) -> tuple[BranchLeftData, ...]:
        """Store what agents below left in that copy and this one did not merge."""
        return await self._stored(self._copies.store_from_below, ())

    async def _stored(self, store: Callable[[UUID, Workplace], T], nothing: T) -> T:
        """Store something out of a workplace of the agent's own.

        When it fails the copy stays, and the agent finishes all the same.
        """
        one = self._workplace
        if one is None or not one.own:
            return nothing
        try:
            return await asyncio.to_thread(store, self._run_id, one.workplace)
        except CopyError as error:
            _log.warning(
                "The workplace of agent %s stays. %s", one.workplace.owner, error
            )
            self._workplace = None
            return nothing

    async def leave(self) -> None:
        """Remove a workplace of its own whose work is stored and reported."""
        one = self._workplace
        if one is None or not one.own:
            return
        try:
            await asyncio.to_thread(self._copies.remove, one.workplace)
        except (CopyError, OSError) as error:
            name = type(error).__name__
            _log.warning(
                "The workplace of agent %s stays. %s", one.workplace.owner, name
            )
