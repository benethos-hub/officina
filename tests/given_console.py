"""The coordinator of a project, moved by hand, for the tests of the server."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messaging.console import (
    AddLink,
    AskConsole,
    ConsoleRequest,
    Done,
    RemoveLink,
)
from benethos_officina_common.messaging.tree import Answer, NotAllowed
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.shared.projects import LinkFields
from given_memory import Memories
from given_runs import Family


class Coordinator:
    """The agent in the console of a project, moved by hand."""

    def __init__(
        self,
        console: Console,
        messages: Messages,
        threads: Threads,
        projects: Projects,
        project: Memories,
        user_id: UUID,
    ) -> None:
        self._console = console
        self._messages = messages
        self._threads = threads
        self._projects = projects
        self._project = project
        self._user_id = user_id
        self._step = 20
        # The agents of the run that began last.
        self.family: Family

    async def begin(self, task: str = "Look around.", by: UUID | None = None) -> None:
        """Begin a run that a person entered with a text.

        That is the user of the test, here and below, when ``by`` names no other.
        """
        run_id = await self._threads.enter(
            self._project.console, task, by=by or self._user_id
        )
        self.family = await self._project.work(run_id)

    async def begin_by_notice(self) -> None:
        """Begin the run that the server entered, since a thread came to rest."""
        run, _ = await self._project.brief()
        self.family = run.family

    @property
    def id(self) -> UUID:
        return self.family.root

    def call(self, request: ConsoleRequest) -> AskConsole:
        self._step += 2
        return AskConsole(
            agent_id=self.id,
            turn=self.family.turn_of(self.id),
            step=self._step,
            call_id="a",
            request=request,
        )

    async def send(self, call: AskConsole) -> str:
        answer = await self._console.ask(call)
        assert isinstance(answer, Done | NotAllowed), answer
        return answer.text if isinstance(answer, Done) else answer.reason

    async def add(
        self, address: str = "https://docs.example/parking", name: str = "docs"
    ) -> str:
        """Add a link."""
        return await self.send(self.call(AddLink(name=name, address=address)))

    async def remove(self, name: str = "docs") -> str:
        """Remove a link."""
        return await self.send(self.call(RemoveLink(name=name)))

    async def gets(self, text: str, by: UUID | None = None) -> None:
        """Let a person write to the coordinator, which takes the text."""
        await self._messages.write(self.id, text, by=by or self._user_id)
        async with self._project.database.transaction() as data:
            waits = await data.person_messages.waiting(self.id)
            await data.person_messages.end(self.id, [one.id for one in waits], "taken")

    async def asks(self, question: str, answer: str, by: UUID | None = None) -> None:
        """Let the coordinator ask a person, who answers. Its next turn begins."""
        await self.family.ask(self.id, question)
        await self.family.wait("ask")
        await self._messages.send_as_person(
            Answer(to=self.id, text=answer), by=by or self._user_id
        )
        await self.family.begin(self.id)

    async def links(self) -> list[LinkFields]:
        return list((await self._projects.one(self._project.project_id)).links)

    async def has(self, *links: LinkFields) -> None:
        """Store links of the project, in place of those before."""
        fields = {"links": list(links)}
        async with self._project.database.transaction() as data:
            await data.projects.change(self._project.project_id, fields)
