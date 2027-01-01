"""The memory of a project, for the tests of the server.

Agents mark points, the console decides on them and the directory is kept short.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from benethos_officina_common.messaging.console import (
    ConsoleAnswer,
    ConsoleBriefing,
    Done,
)
from benethos_officina_common.messaging.memory import (
    AskMemory,
    Evidence,
    MarkPoint,
    MemoryRequest,
    PointKind,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import (
    PointLevel,
    PointState,
    RunState,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, NewEntry
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.shared.memory import Change, NewPoint, Point
from benethos_officina_server.shared.records import Run, Thread
from given_messages import given
from given_runs import Family, Work


class Marking:
    """The agents of one run and what they ask of the memory."""

    def __init__(self, memory: Memory, family: Family, database: Database) -> None:
        self._memory = memory
        self._database = database
        self.family = family
        self.root = family.root
        self._step = 10

    def point(self, **fields: Any) -> MarkPoint:
        """Return a request that marks a point."""
        known = {
            "point_kind": PointKind.FACT,
            "text": "The fee is rounded up.",
            "reason": "Two tests depend on it.",
            "evidence": (Evidence(sort="file", text="fees.py:12"),),
            "corrects": None,
        }
        return given(MarkPoint, **known | fields)

    async def ask(
        self,
        request: MemoryRequest,
        agent_id: UUID | None = None,
        turn: int | None = None,
    ) -> ConsoleAnswer:
        self._step += 2
        return await self._memory.ask(self.call(request, agent_id, turn))

    def call(
        self,
        request: MemoryRequest,
        agent_id: UUID | None = None,
        turn: int | None = None,
    ) -> AskMemory:
        return AskMemory(
            agent_id=agent_id or self.root,
            turn=turn or self.family.turn_of(agent_id or self.root),
            step=self._step,
            call_id="a",
            request=request,
        )

    async def mark(self, agent_id: UUID | None = None, **fields: Any) -> int:
        """Mark a point and return its number."""
        answer = await self.ask(self.point(**fields), agent_id)
        assert isinstance(answer, Done), answer
        return int(answer.text.split()[1])

    async def old_note(self, agent_id: UUID | None = None, text: str = "a") -> int:
        """Store a note at the level of an agent, as every agent once marked one."""
        async with self._database.transaction() as data:
            run = await data.runs.one(self.family.run_id)
            assert run is not None
            return await data.points.add(
                NewPoint(
                    level=PointLevel.AGENT,
                    project_id=run.project_id,
                    thread_id=run.thread_id,
                    agent_id=agent_id or self.root,
                    turn=1,
                    kind=PointKind.NOTE,
                    text=text,
                    found_by=agent_id or self.root,
                )
            )

    async def told(self, request: MemoryRequest, agent_id: UUID | None = None) -> str:
        answer = await self.ask(request, agent_id)
        assert isinstance(answer, Done), answer
        return answer.text

    async def refused(
        self, request: MemoryRequest, agent_id: UUID | None = None
    ) -> str:
        answer = await self.ask(request, agent_id)
        assert isinstance(answer, NotAllowed), answer
        return answer.reason

    async def spawn(self, kind: str, by: UUID | None = None) -> UUID:
        """Spawn an agent and begin its turn."""
        before = {one.id for one in await self.family.agents()}
        call_id = f"{kind}-{len(before)}"
        await self.family.spawn(call_id, kind, by)
        (new,) = {one.id for one in await self.family.agents()} - before
        await self.family.begin(new)
        return new


class Memories:
    """A project whose threads leave points and whose console decides on them."""

    def __init__(
        self,
        database: Database,
        threads: Threads,
        work: Work,
        marking_of: Callable[[Family], Marking],
        console: UUID,
        project_id: UUID,
        user_id: UUID,
    ) -> None:
        self.database = database
        self._threads = threads
        self.work = work
        self.marking_of = marking_of
        self.console = console
        self.project_id = project_id
        self._user_id = user_id

    async def thread(self, title: str = "Fees") -> UUID:
        thread = await self._threads.open(
            self.project_id, title, None, by=self._user_id
        )
        return thread.id

    async def begin(self, thread_id: UUID, *, go_on: bool = False) -> Marking:
        run_id = await self._threads.enter(
            thread_id, "a", go_on=go_on, by=self._user_id
        )
        return self.marking_of(await self.work(run_id))

    async def leave(
        self, thread_id: UUID, *texts: str, go_on: bool = False
    ) -> list[int]:
        """Let a run mark points and end. Return the numbers of the offers."""
        before = {one.id for one in await self.entries()}
        run = await self.begin(thread_id, go_on=go_on)
        for text in texts:
            await run.mark(text=text)
        await run.family.finish(run.root)
        return [one.id for one in await self.entries() if one.id not in before]

    async def coordinate(self) -> tuple[Marking, str]:
        """Begin the run of the console that is next. Return it and what it is told."""
        run, console = await self.brief()
        return run, console.points or ""

    async def brief(self, *, go_on: bool = False) -> tuple[Marking, ConsoleBriefing]:
        """Begin the run of the console that is next. Return it and what it gets.

        Its first turn is lost, and the second one is told the same.
        """
        line = await self._threads.runs(self.console)
        waits = [one.id for one in line if one.state == "opened"]
        run_id = (
            waits[0]
            if waits
            else await self._threads.enter(
                self.console, "b", go_on=go_on, by=self._user_id
            )
        )
        family = await self.work(run_id)
        briefing = await family.begin(family.root)
        assert isinstance(briefing, Briefing), briefing
        assert briefing.console is not None
        return self.marking_of(family), briefing.console

    async def entries(self) -> list[Point]:
        async with self.database.transaction() as data:
            return await data.points.of_project(self.project_id)

    async def entry(self, number: int) -> tuple[Point, list[Change]]:
        async with self.database.transaction() as data:
            point = await data.points.one(number)
            assert point is not None
            return point, await data.points.changes_of(number)

    async def of_thread(self, thread_id: UUID) -> list[Point]:
        async with self.database.transaction() as data:
            return await data.points.of_thread(thread_id)

    async def states(self, thread_id: UUID) -> set[PointState]:
        return {one.state for one in await self.of_thread(thread_id)}


class Upkeep:
    """A project whose directory holds two lines."""

    def __init__(
        self, project: Memories, by_person: MemoryByPerson, runs: Runs, user_id: UUID
    ) -> None:
        self.project = project
        self.by_person = by_person
        self._runs = runs
        self._user_id = user_id

    async def write(self, *texts: str, **more: Any) -> list[int]:
        """Let a person write entries."""
        return [
            await self.by_person.write(
                self.project.project_id,
                NewEntry(kind=PointKind.CONVENTION, text=one, **more),
                by=self._user_id,
            )
            for one in texts
        ]

    async def fill(self) -> list[int]:
        """Write one entry more than fits."""
        return await self.write(*["a" * 40] * 3)

    async def thread(self) -> Thread | None:
        async with self.project.database.transaction() as data:
            threads = await data.threads.of_project(self.project.project_id)
        return next((one for one in threads if one.kind == ThreadKind.UPKEEP), None)

    async def runs(self) -> list[Run]:
        thread = await self.thread()
        if thread is None:
            return []
        async with self.project.database.transaction() as data:
            return list(await data.runs.of_thread(thread.id))

    async def states(self) -> list[RunState]:
        return [one.state for one in await self.runs()]

    async def begin(self) -> Family:
        """Begin the newest run."""
        return await self.project.work((await self.runs())[-1].id)

    async def end(self, *, failed: bool = False) -> None:
        family = await self.begin()
        await (family.fail if failed else family.finish)(family.root)

    async def stop(self) -> None:
        await self._runs.stop((await self.runs())[-1].id, by=self._user_id)
