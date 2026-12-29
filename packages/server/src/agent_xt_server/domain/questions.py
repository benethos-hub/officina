"""Take the questions of the agents and the answers to them."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from agent_xt_common.messages import TurnOver
from agent_xt_common.tree import Accepted, AnswerAgent, AskAbove, NotAllowed
from agent_xt_server.data.database import Database, Transaction
from agent_xt_server.data.records import Agent, StoredCall
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.waiting import agent_at_work, give_result, is_known


class UnknownAskerError(Exception):
    """There is no agent with this id."""


class NoQuestionError(Exception):
    """The agent has no question that waits for a person."""


class Questions:
    """Carries questions up and answers down.

    A question goes to the parent of an agent. That of a root goes to a
    person.
    """

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def ask(self, request: AskAbove) -> Accepted | NotAllowed | TurnOver:
        """Store a question. The parent gets it when the agent waits."""
        async with self._database.transaction() as data:
            agent = await agent_at_work(data, request)
            if agent is None:
                return TurnOver()
            if await is_known(data, request):
                return Accepted()
            if agent.question is not None:
                return NotAllowed(reason="You have asked already. Ask one at a time.")
            question = f"{request.question}\n\nTried so far:\n{request.tried}"
            await data.agents.change(replace(agent, question=question))
            await data.calls.add(
                StoredCall(
                    agent_id=agent.id,
                    step=request.step,
                    call_id=request.call_id,
                    child_id=None,
                    outcome=None,
                    result=None,
                )
            )
        await self._live.tell(agent.run_id, run_changed=False)
        return Accepted()

    async def answer(self, request: AnswerAgent) -> Accepted | NotAllowed | TurnOver:
        """Give a child its answer. Its parent waits for it again."""
        async with self._database.transaction() as data:
            parent = await agent_at_work(data, request)
            if parent is None:
                return TurnOver()
            if await is_known(data, request):
                return Accepted()
            child = await data.agents.lock(request.child_id)
            if child is None or child.parent_id != parent.id or child.question is None:
                return NotAllowed(
                    reason="You have spawned no agent with this id that has a question."
                )
            await data.calls.add(
                StoredCall(
                    agent_id=parent.id,
                    step=request.step,
                    call_id=request.call_id,
                    child_id=child.id,
                    outcome=None,
                    result=None,
                )
            )
            goes_on = await _give_answer(data, child, request.answer)
        await self._tell(parent.run_id, goes_on)
        return Accepted()

    async def answer_as_person(self, agent_id: UUID, answer: str) -> None:
        """Give the root of a run the answer of a person.

        Raise ``UnknownAskerError`` or ``NoQuestionError``.
        """
        async with self._database.transaction() as data:
            run_id = await data.agents.run_of(agent_id)
            if run_id is None:
                raise UnknownAskerError(str(agent_id))
            await data.runs.lock(run_id)
            agent = await data.agents.lock(agent_id)
            if agent is None or agent.parent_id is not None or agent.question is None:
                raise NoQuestionError(str(agent_id))
            goes_on = await _give_answer(data, agent, answer)
        await self._tell(run_id, goes_on)

    async def _tell(self, run_id: UUID, goes_on: bool) -> None:
        if goes_on:
            self._tasks.wake()
        await self._live.tell(run_id, run_changed=False)


async def _give_answer(data: Transaction, agent: Agent, answer: str) -> bool:
    """Store an answer. Return whether the agent goes on now."""
    call = await data.calls.question_of(agent.id)
    await data.agents.change(replace(agent, question=None))
    return call is not None and await give_result(data, call, "answered", answer)
