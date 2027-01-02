"""Projects in which something waits for a person, for the tests of the server."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.tree import AskVerdict
from benethos_officina_common.states import PointLevel, PointState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.shared.memory import NewPoint
from given_runs import Family, Work


@dataclass
class Filled:
    """A project, and what names something in it."""

    id: UUID
    name: str
    # The threads by what they are called behind the name of the project.
    threads: dict[str, UUID] = field(default_factory=dict)
    run_ids: list[UUID] = field(default_factory=list)
    # The agents of the run that began last in a thread.
    families: dict[str, Family] = field(default_factory=dict)

    def names(self) -> list[str]:
        """Return the name and every id, to find them in an answer."""
        agents = (one.root for one in self.families.values())
        ids = (self.id, *self.threads.values(), *self.run_ids, *agents)
        return [self.name, *map(str, ids)]


class Filling:
    """Lets something wait in a project, each kind in a thread of its own.

    A point for the memory waits in no thread. Called with a name it enters a project
    with one of each kind, and with an agent that works.
    """

    def __init__(
        self,
        database: Database,
        projects: Projects,
        threads: Threads,
        work: Work,
        verdicts: Verdicts,
        user_id: UUID,
    ) -> None:
        self._database = database
        self._projects = projects
        self._threads = threads
        self._work = work
        self._verdicts = verdicts
        # Who enters the projects and everything in them from now on.
        self.by = user_id

    async def __call__(self, name: str) -> Filled:
        found = await self.enter(name)
        await self.question(found)
        await self.begin(found, "works")
        await self.command(found)
        await self.pause(found)
        await self.line(found)
        await self.result(found)
        await self.point(found)
        return found

    async def enter(self, name: str) -> Filled:
        """Enter a project in which nothing waits."""
        project = await self._projects.enter(
            name,
            makes_repository=True,
            # A search and the list of the skills can find the project.
            description="tide",
            skills=("gone",),
            # Every thread works at the same time.
            threads_at_work=9,
            by=self.by,
        )
        return Filled(project.id, name)

    async def begin(self, found: Filled, title: str) -> Family:
        """Open a thread, and begin a run in it."""
        named = f"{found.name} tide {title}"
        thread = await self._threads.open(found.id, named, None, by=self.by)
        found.threads[title] = thread.id
        found.families[title] = await self._work(await self._enter(found, title))
        return found.families[title]

    async def _enter(self, found: Filled, title: str) -> UUID:
        """Enter a run at the end of the line of a thread."""
        thread_id, task = found.threads[title], f"{found.name} {title}"
        run_id = await self._threads.enter(thread_id, task, "engineer", by=self.by)
        found.run_ids.append(run_id)
        return run_id

    async def question(self, found: Filled, title: str = "asks") -> None:
        family = await self.begin(found, title)
        await family.ask(family.root, f"{found.name} which one?")
        await family.wait("ask")

    async def command(self, found: Filled, title: str = "confirms") -> None:
        family = await self.begin(found, title)
        call = family._call(family.root, "make", 2)
        await self._verdicts.ask(AskVerdict(**call, command="make", reason="Why?"))
        await family.wait("make")

    async def pause(self, found: Filled, title: str = "pays") -> None:
        """Let an agent wait until a person adds money."""
        family = await self.begin(found, title)
        await family.pause(reason="money")

    async def line(self, found: Filled, title: str = "fails") -> None:
        """Let a run fail while another one is behind it."""
        family = await self.begin(found, title)
        await self._enter(found, title)
        await family.fail(family.root)

    async def result(self, found: Filled, title: str = "checked") -> None:
        """Let the coordinator have checked a result, in any run."""
        family = await self.begin(found, title)
        await family.finish(family.root)
        async with self._database.transaction() as data:
            await data.threads.set_checked(found.threads[title], family.run_id)

    async def point(self, found: Filled) -> None:
        async with self._database.transaction() as data:
            number = await data.points.add(
                NewPoint(
                    level=PointLevel.PROJECT,
                    project_id=found.id,
                    kind=PointKind.FACT,
                    text=f"{found.name} tide is high.",
                    state=PointState.OFFERED,
                )
            )
            await data.points.give([number], to_person=True)
