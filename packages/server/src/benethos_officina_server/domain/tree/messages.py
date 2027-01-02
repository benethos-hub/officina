"""Carry the messages between the agents, and between a person and an agent.

A message goes one level up or one level down. The level above the root of a
run is a person.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.tree import (
    Accepted,
    AgentMessage,
    Answer,
    NotAllowed,
    Question,
    SendMessage,
)
from benethos_officina_common.messaging.turns import PersonMessage
from benethos_officina_common.states import RunPurpose, ThreadKind
from benethos_officina_common.texts import MAX_WITH_FILES
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.places import need_right
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.given_files import (
    give_to_project,
    with_files,
)
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.states import is_at_end
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.waiting import (
    agent_at_work,
    give_result,
    is_known,
)
from benethos_officina_server.shared.runs import Agent, Run, StoredCall


class UnknownReceiverError(Exception):
    """There is no agent with this id, or the one who asks does not see it."""


class MessageRefusedError(Exception):
    """The one who sends may not write this. The text says why."""


class Messages:
    """Takes the messages and lets the agents that waited for one go on."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, questions_per_agent: int
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._questions_per_agent = questions_per_agent

    async def send(self, request: SendMessage) -> Accepted | NotAllowed | TurnOver:
        """Take a message of an agent. The agent waits for what comes back."""
        async with self._database.transaction() as data:
            sender = await agent_at_work(data, request)
            if sender is None:
                return TurnOver()
            if await is_known(data, request):
                return Accepted()
            message = request.message
            if isinstance(message, Question) and await self._asked_enough(data, sender):
                return NotAllowed(
                    reason="You have asked often enough. End with what you have and say"
                    " what is missing."
                )
            try:
                goes_on = await deliver(data, sender, message)
            except MessageRefusedError as error:
                return NotAllowed(reason=str(error))
            await data.calls.add(
                StoredCall(
                    agent_id=sender.id,
                    step=request.step,
                    call_id=request.call_id,
                    # The answer to a question comes from above.
                    child_id=message.to if isinstance(message, Answer) else None,
                    outcome=None,
                    result=None,
                    question=_asked(message) if isinstance(message, Question) else None,
                )
            )
        await self._tell(sender.run_id, goes_on)
        return Accepted()

    async def _asked_enough(self, data: Transaction, sender: Agent) -> bool:
        """Say whether an agent may ask the one above it no more.

        Each answer begins a new turn of both. A person answers as often as they want.
        """
        if sender.parent_id is None:
            return False
        return await data.calls.asked(sender.id) >= self._questions_per_agent

    async def send_as_person(
        self,
        message: Answer,
        files: Sequence[UUID] = (),
        *,
        by: UUID,
    ) -> None:
        """Take a message of a person, with the files that go along.

        ``by`` is the user. No agent learns who it is.

        Raise ``UnknownReceiverError``, ``NotAllowedError``, ``MessageRefusedError`` or
        ``TextFilesError``.
        """
        async with self._database.transaction() as data:
            run = await lock_run_of(data, message.to, Right.OPERATE, by=by)
            await _count_anew(data, run)
            told = await _with_their_files(data, run.id, message.text, files, by)
            goes_on = await deliver(data, None, message, told.text, by)
        await self._tell(run.id, goes_on)
        self._tell_of_files(told.project_id)

    async def write(
        self,
        agent_id: UUID,
        text: str,
        files: Sequence[UUID] = (),
        *,
        by: UUID,
    ) -> None:
        """Store what a person writes to an agent. It waits for the next request.

        ``by`` is the user. No agent learns who it is.

        Raise ``UnknownReceiverError``, ``NotAllowedError``, or ``MessageRefusedError``
        when the agent is at its end, works alone or answers in a chat, and
        ``TextFilesError``.
        """
        async with self._database.transaction() as data:
            run = await lock_run_of(data, agent_id, Right.OPERATE, by=by)
            await _refuse_in_chat(data, run)
            await _count_anew(data, run)
            told = await _with_their_files(data, run.id, text, files, by)
            await write_to(data, agent_id, told.text, by)
        await self._live.tell(run.id, run_changed=False)
        self._tell_of_files(told.project_id)

    def _tell_of_files(self, project_id: UUID | None) -> None:
        if project_id is not None:
            self._live.put(Change("project", project_id=project_id))

    async def _tell(self, run_id: UUID, goes_on: bool) -> None:
        if goes_on:
            self._tasks.wake()
        await self._live.tell(run_id, run_changed=False)


async def lock_run_of(
    data: Transaction, agent_id: UUID, right: Right, *, by: UUID
) -> Run:
    """Hold the run of an agent for what a person does with the agent.

    Raise ``UnknownReceiverError``, also when ``by`` does not see the run, and
    ``NotAllowedError`` when ``by`` lacks the right.
    """
    run_id = await data.agents.run_of(agent_id)
    run = None if run_id is None else await data.runs.lock(run_id)
    await need_right(
        data, right, "agent", agent_id, by=by, unknown=UnknownReceiverError
    )
    if run is None:
        raise UnknownReceiverError(str(agent_id))
    return run


@dataclass(frozen=True)
class _Told:
    """A text as the agent gets it, and the project that got its files, if any."""

    text: str
    project_id: UUID | None = None


async def _with_their_files(
    data: Transaction,
    run_id: UUID,
    text: str,
    files: Sequence[UUID],
    by: UUID | None,
) -> _Told:
    if not files:
        return _Told(text)
    project = await data.projects.of_run(run_id)
    given = await give_to_project(data, project, files, by)
    return _Told(with_files(text, given), project.id if project else None)


async def _refuse_in_chat(data: Transaction, run: Run) -> None:
    """Refuse a text beside the line of a chat. The later runs would not learn of it."""
    if await data.chats.one(run.thread_id) is not None:
        raise MessageRefusedError("Write the next text into the chat itself.")


async def _count_anew(data: Transaction, run: Run) -> None:
    """Count the runs that notices began anew, when a person writes to a console."""
    thread = await data.threads.one(run.thread_id)
    if thread is not None and thread.kind == ThreadKind.CONSOLE and not thread.held:
        await data.threads.release(thread.id)


def _asked(question: Question) -> str:
    return f"{question.text}\n\nTried so far:\n{question.tried}"


async def works_alone(data: Transaction, run_id: UUID) -> bool:
    """Say whether nobody may tell the agent of a run anything while it works.

    What it writes for a request to merge leaves the system. A text of a person or of
    the coordinator could get into it.
    """
    run = await data.runs.one(run_id)
    return run is not None and run.purpose == RunPurpose.REQUEST_TO_MERGE


async def write_to(
    data: Transaction, agent_id: UUID, text: str, by: UUID | None = None
) -> None:
    """Store a text for an agent whose run is locked.

    ``by`` is the user, when a person wrote it. Raise ``MessageRefusedError`` when the
    agent is at its end or works alone.
    """
    agent = await data.agents.lock(agent_id)
    if agent is None or is_at_end(agent):
        raise MessageRefusedError("The agent is at its end and takes no message.")
    if await works_alone(data, agent.run_id):
        raise MessageRefusedError(
            "The agent makes a request to merge. It takes no message."
        )
    message = PersonMessage(id=uuid4(), text=text, time=datetime.now(UTC))
    await data.person_messages.add(agent_id, message, by)


async def deliver(
    data: Transaction,
    sender: Agent | None,
    message: AgentMessage,
    told: str | None = None,
    by: UUID | None = None,
) -> bool:
    """Check who writes to whom, and hand an answer to the agent that asked.

    A question is kept in the call of its sender, which the caller stores. The level
    above gets it when that agent waits.

    ``told`` takes the place of the text of an answer, when files came with it.
    ``sender`` is ``None`` for a person, and ``by`` is the user. The run is locked.
    Return whether the receiver goes on now. Raise ``MessageRefusedError``.
    """
    match message:
        case Question():
            if sender is None:
                raise MessageRefusedError("A person has no level above.")
            if sender.question is not None:
                raise MessageRefusedError("You have asked already. Ask one at a time.")
            if await works_alone(data, sender.run_id):
                raise MessageRefusedError(
                    "Nobody answers a question in this run. End it and say what is"
                    " missing."
                )
            return False
        case Answer():
            receiver = await data.agents.lock(message.to)
            above = None if sender is None else sender.id
            if (
                receiver is None
                or receiver.parent_id != above
                or receiver.question is None
            ):
                raise MessageRefusedError(
                    "No agent directly below you with this id has a question."
                )
            call = await data.calls.question_of(receiver.id)
            return call is not None and await give_result(
                data, call, "answered", told or message.text, MAX_WITH_FILES, by
            )
