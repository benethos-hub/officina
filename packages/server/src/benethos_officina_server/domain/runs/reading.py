"""Read what is stored about the runs."""

from __future__ import annotations

from dataclasses import replace
from typing import Protocol
from uuid import UUID

from benethos_officina_common.states import AgentState, RunState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.rights import may_see
from benethos_officina_server.shared.runs import Agent, Run, StoredEvent
from benethos_officina_server.shared.waiting import (
    HeldLine,
    PausedForPerson,
    WaitingForPerson,
    WaitingResult,
)

# The layers above take these from here and not from the data.
__all__ = [
    "Agent",
    "AgentState",
    "HeldLine",
    "PausedForPerson",
    "Reader",
    "Run",
    "RunState",
    "StoredEvent",
    "StoredRuns",
    "UnknownRunError",
    "WaitingForPerson",
    "WaitingResult",
]


class UnknownRunError(Exception):
    """There is no run with this id, or the one who asks does not see it."""


class Reader(Protocol):
    """What reads the runs.

    ``by`` is the user who reads. A run of a chat that is private to another user does
    not exist for them. The lists over several projects hold those of the projects that
    ``by`` reads.
    """

    async def runs(
        self,
        project_id: UUID | None = None,
        *,
        at_work: bool = False,
        by: UUID,
        after: UUID | None = None,
        most: int | None = None,
    ) -> list[Run]:
        """Return every run, the newest first.

        Only the projects that ``by`` reads are in it.

        A project leaves those of the project, and ``at_work`` those that have begun and
        not ended, or begin next. With ``after`` they begin behind that run. At most
        ``most`` come. Raise ``UnknownRunError`` when ``by`` sees no run with the id
        ``after``.
        """
        ...

    async def run(self, run_id: UUID, *, by: UUID) -> Run:
        """Return one run or raise ``UnknownRunError``."""
        ...

    async def run_of_anybody(self, run_id: UUID) -> Run:
        """Return one run for the server itself, or raise ``UnknownRunError``."""
        ...

    async def agents(self, run_id: UUID) -> list[Agent]:
        """Return the agents of a run, the oldest first.

        Whether the reader sees the run is for ``run`` to say. That holds for the events
        too.
        """
        ...

    async def events(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order."""
        ...

    async def waiting(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[WaitingForPerson]:
        """Return the questions and commands that wait for a person, the oldest first.

        They come from all runs or from those of a project.
        """
        ...

    async def held_lines(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[HeldLine]:
        """Return the lines that are held while runs wait in them, the oldest first."""
        ...

    async def waiting_results(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[WaitingResult]:
        """Return the results on which a person decides, the oldest first."""
        ...

    async def waiting_pauses(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[PausedForPerson]:
        """Return the paused agents that wait for a person, the oldest first."""
        ...

    async def reads(self, project_id: UUID | None, *, by: UUID) -> bool:
        """Say whether ``by`` reads a project. Without one it is about a chat."""
        ...


class StoredRuns:
    """Reads the runs from the database."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def runs(
        self,
        project_id: UUID | None = None,
        *,
        at_work: bool = False,
        by: UUID,
        after: UUID | None = None,
        most: int | None = None,
    ) -> list[Run]:
        last = None if after is None else await self.run(after, by=by)
        # A run of a project that the user does not read is no run to begin behind.
        if last is not None and not await self.reads(last.project_id, by=by):
            raise UnknownRunError(str(after))
        async with self._database.transaction() as data:
            return await data.runs.every(
                project_id, at_work=at_work, by=by, after=last, most=most
            )

    async def run(self, run_id: UUID, *, by: UUID) -> Run:
        run = await self.run_of_anybody(run_id)
        if not may_see(by, run.private_to):
            raise UnknownRunError(str(run_id))
        return run

    async def run_of_anybody(self, run_id: UUID) -> Run:
        async with self._database.transaction() as data:
            run = await data.runs.one(run_id)
        if run is None:
            raise UnknownRunError(str(run_id))
        return run

    async def agents(self, run_id: UUID) -> list[Agent]:
        async with self._database.transaction() as data:
            agents = await data.agents.of_run(run_id)
            commands = await data.calls.commands_of(run_id)
            messages = await data.person_messages.waiting_in(run_id)
        return [
            replace(
                one,
                # One that was stopped waits for nobody any more.
                commands=tuple(c for c in commands if c.agent_id == one.id)
                if one.state == AgentState.WAITING
                else (),
                messages=messages.get(one.id, ()),
            )
            for one in agents
        ]

    async def events(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        async with self._database.transaction() as data:
            return await data.events.of_run(run_id, after, limit)

    async def waiting(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[WaitingForPerson]:
        async with self._database.transaction() as data:
            return await data.waiting.every(project_id, by=by)

    async def held_lines(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[HeldLine]:
        async with self._database.transaction() as data:
            return await data.waiting.held_lines(project_id, by=by)

    async def waiting_results(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[WaitingResult]:
        async with self._database.transaction() as data:
            return await data.waiting_results.every(project_id, by=by)

    async def waiting_pauses(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[PausedForPerson]:
        async with self._database.transaction() as data:
            return await data.waiting_pauses.every(project_id, by=by)

    async def reads(self, project_id: UUID | None, *, by: UUID) -> bool:
        if project_id is None:
            return True
        async with self._database.transaction() as data:
            return await data.projects.is_read_by(project_id, by)
