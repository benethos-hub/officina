"""The agents of a run and the threads of a project, for the tests of the server.

A test moves them by hand, as the workers would.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from httpx import AsyncClient

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.event_data import (
    AgentFailedData,
    AgentFinishedData,
    AgentWaitsData,
    BranchStoredData,
    ModelRequestedData,
    ModelRespondedData,
    WaitingCall,
)
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentPaused,
    AgentWaits,
    BranchStored,
    ModelRequested,
    ModelResponded,
)
from benethos_officina_common.messaging.outcomes import Outcome
from benethos_officina_common.messaging.pauses import AgentPausedData, PauseReason
from benethos_officina_common.messaging.tree import (
    Accepted,
    Answer,
    NotAllowed,
    Question,
    SendMessage,
    SpawnAgent,
)
from benethos_officina_common.messaging.turns import (
    BeginTurn,
    Briefing,
    BringIn,
    CloseCopy,
    CopyClosed,
    NothingToDo,
    Task,
)
from benethos_officina_common.states import Author
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.opening import open_thread
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.reading import Agent, AgentState, StoredRuns
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.tree import Tree
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given


async def open_as_coordinator(database: Database, project_id: UUID, title: str) -> UUID:
    """Open a thread as the coordinator of a project does.

    The coordinator is woken for what becomes of such a thread. One that a person
    opened wakes it with a question alone.
    """
    async with database.transaction() as data:
        thread = await open_thread(data, project_id, title, by=Author.COORDINATOR)
    return thread.id


class Family:
    """The agents of one run, moved by hand as their workers would."""

    def __init__(
        self,
        root: Task,
        turns: Turns,
        tree: Tree,
        messages: Messages,
        events: Events,
        tasks: Tasks,
        published: list[Task],
        reader: StoredRuns,
    ) -> None:
        self.root = root.agent_id
        self.run_id = root.run_id
        self._turns = turns
        self._tree = tree
        self._messages = messages
        self._events = events
        self._tasks = tasks
        self._published = published
        self._reader = reader
        self._turn: dict[UUID, int] = {}
        self._seq: dict[UUID, int] = {}

    async def begin(self, agent_id: UUID) -> Briefing | NothingToDo:
        """Begin a turn with the newest task of an agent."""
        await self._tasks.publish()
        task = [one for one in self._published if one.agent_id == agent_id][-1]
        briefing = await self._turns.begin(BeginTurn(id=uuid4(), task=task))
        if isinstance(briefing, Briefing):
            self._turn[agent_id] = briefing.turn
            self._seq[agent_id] = briefing.last_seq
        return briefing

    async def briefing(self) -> Briefing:
        """Begin a turn of the root and return what it is told."""
        briefing = await self.begin(self.root)
        assert isinstance(briefing, Briefing), briefing
        return briefing

    async def new_tasks(self) -> set[UUID]:
        """Publish what is stored. Return the agents that got a task by it."""
        before = len(self._published)
        await self._tasks.publish()
        return {task.agent_id for task in self._published[before:]}

    async def spawn(
        self, call_id: str, kind: str = "helper", by: UUID | None = None, **other: Any
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(by or self.root, call_id, 2)
        fields: dict[str, Any] = {
            "type": kind,
            "task": f"part {call_id}",
            "workflow": None,
            "begins_from": None,
        }
        return await self._tree.spawn(SpawnAgent(**call | fields | other))

    def turn_of(self, agent_id: UUID) -> int:
        return self._turn[agent_id]

    def _call(self, agent_id: UUID, call_id: str, step: int) -> dict[str, Any]:
        turn = self._turn[agent_id]
        return {"agent_id": agent_id, "turn": turn, "step": step, "call_id": call_id}

    async def ask(
        self,
        agent_id: UUID,
        question: str = "Why?",
        call_id: str = "ask",
        step: int = 2,
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(agent_id, call_id, step)
        return await self._messages.send(
            SendMessage(**call, message=Question(text=question, tried="Nothing."))
        )

    async def answer(
        self,
        parent_id: UUID,
        child_id: UUID,
        answer: str = "So.",
        call_id: str = "answer",
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(parent_id, call_id, 4)
        return await self._messages.send(
            SendMessage(**call, message=Answer(to=child_id, text=answer))
        )

    def _frame(self, agent_id: UUID) -> dict[str, Any]:
        self._seq[agent_id] += 1
        return {
            "id": uuid4(),
            "run_id": self.run_id,
            "agent_id": agent_id,
            "turn": self._turn[agent_id],
            "seq": self._seq[agent_id],
            "time": datetime.now(UTC),
        }

    async def wait(self, *call_ids: str, agent_id: UUID | None = None) -> None:
        calls = tuple(
            WaitingCall(call_id=one, tool="a_tool", waits_for="result")
            for one in call_ids
        )
        frame = self._frame(agent_id or self.root)
        await self._events.take(AgentWaits(**frame, data=AgentWaitsData(calls=calls)))

    async def requested(self) -> None:
        data = given(ModelRequestedData, request=2)
        await self._events.take(ModelRequested(**self._frame(self.root), data=data))

    async def answered(self) -> None:
        data = given(
            ModelRespondedData,
            text=cut_text(""),
            tools=(),
            tools_cut=False,
            input_tokens=7,
            output_tokens=3,
            cache_read_tokens=0,
            cache_write_tokens=0,
            thinking_tokens=0,
            context_window=100,
        )
        await self._events.take(ModelResponded(**self._frame(self.root), data=data))

    async def finish(
        self, agent_id: UUID, result: str = "done", outcome: Outcome | None = None
    ) -> None:
        data = AgentFinishedData(
            result=cut_text(result),
            requests=1,
            input_tokens=2,
            output_tokens=3,
            outcome=outcome,
        )
        await self._events.take(AgentFinished(**self._frame(agent_id), data=data))

    async def fail(self, agent_id: UUID) -> None:
        data = AgentFailedData(error="Error", message=cut_text("broken"))
        await self._events.take(AgentFailed(**self._frame(agent_id), data=data))

    async def pause(
        self, agent_id: UUID | None = None, reason: PauseReason = "provider_away"
    ) -> None:
        """End the turn of an agent as its worker does, such as without a provider."""
        data = AgentPausedData(
            reason=reason, error="ModelServerError", message=cut_text("away")
        )
        frame = self._frame(agent_id or self.root)
        await self._events.take(AgentPaused(**frame, data=data))

    async def agents(self) -> list[Agent]:
        return await self._reader.agents(self.run_id)

    async def children(self) -> list[UUID]:
        return [one.id for one in await self.agents() if one.parent_id is not None]

    async def state(self, agent_id: UUID | None = None) -> AgentState:
        wanted = agent_id or self.root
        return next(one.state for one in await self.agents() if one.id == wanted)


Work = Callable[[UUID], Awaitable[Family]]


class Yard:
    """A project whose threads leave work, and the queue of its tasks."""

    def __init__(
        self,
        project_id: UUID,
        api: AsyncClient,
        threads: Threads,
        work: Work,
        events: Events,
        tasks: Tasks,
        closing: Closing,
        queues: tuple[list[CloseCopy], list[BringIn]],
        user: dict[str, str] | None,
        user_id: UUID,
    ) -> None:
        self.project_id = project_id
        self.api = api
        # Who asks through ``api``.
        self.user = user
        self._user_id = user_id
        self._threads = threads
        self._work = work
        self._events = events
        self._tasks = tasks
        self._closing = closing
        self._to_close, self._to_bring_in = queues

    async def thread(self, title: str) -> UUID:
        thread = await self._threads.open(
            self.project_id, title, None, by=self._user_id
        )
        return thread.id

    async def run(
        self, thread: UUID, commit: str | None = None, *, closed: bool = True
    ) -> CloseCopy:
        """Let a run finish and leave a commit. Return the task to close its copy."""
        run_id = await self._threads.enter(thread, "a", "engineer", by=self._user_id)
        family = await self._work(run_id)
        if commit is not None:
            await self._leave(family, commit)
        await family.finish(family.root)
        await self._tasks.publish()
        task = self._to_close[-1]
        if closed:
            await self.close_copy(task)
        return task

    async def close_copy(self, task: CloseCopy) -> None:
        owner = task.workplace.owner
        await self._closing.closed(
            given(CopyClosed, task=task.id, owner=owner, branch=None, kept=None)
        )

    async def close(self, thread: UUID, take: bool | None = True) -> Any:
        """Close a thread and return its result."""
        body = None if take is None else {"take_result": take}
        answer = await self.api.post(f"/api/threads/{thread}/close", json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()["result"]

    async def result(self, thread: UUID) -> Any:
        return (await self.api.get(f"/api/threads/{thread}")).json()["result"]

    async def state(self, thread: UUID) -> Any:
        return (await self.api.get(f"/api/threads/{thread}")).json()["state"]

    async def begin_last(self, thread: UUID) -> Family:
        """Begin the run at the end of the line of a thread."""
        *_, last = (await self.api.get(f"/api/threads/{thread}/runs")).json()
        return await self._work(UUID(last["id"]))

    async def end(
        self, family: Family, commit: str | None, outcome: Outcome | None, said: str
    ) -> None:
        """Let a run finish with a commit and with what the server acts on."""
        if commit is not None:
            await self._leave(family, commit)
        await family.finish(family.root, said, outcome)
        await self._tasks.publish()
        await self.close_copy(self._to_close[-1])

    async def _leave(self, family: Family, commit: str) -> None:
        data = BranchStoredData(
            branch=commit[:4], commit=commit, origin=None, thread=None
        )
        frame = family._frame(family.root)
        await self._events.take(BranchStored(**frame, data=data))

    async def handed_out(self) -> list[BringIn]:
        """Return the tasks to bring a result in that are new since the last look."""
        before = len(self._to_bring_in)
        await self._tasks.publish()
        return self._to_bring_in[before:]
