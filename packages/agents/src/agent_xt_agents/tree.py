"""What an agent asks of the tree it belongs to, from inside a turn."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from pydantic_ai.exceptions import CallDeferred, ToolFailed

from agent_xt_agents.reporting import given_id
from agent_xt_common.tree import (
    Accepted,
    AnswerAgent,
    AskAbove,
    CallResult,
    NotAllowed,
    SpawnAgent,
)


class TreeServer(Protocol):
    """Where the requests go. The connection to the server is one."""

    async def spawn_agent(self, request: SpawnAgent) -> Accepted | NotAllowed: ...

    async def ask_above(self, request: AskAbove) -> Accepted | NotAllowed: ...

    async def answer_agent(self, request: AnswerAgent) -> Accepted | NotAllowed: ...


class Tree:
    """Sends the calls of one agent in one turn.

    ``step`` is the number of the step with the last answer of the model.
    Every call belongs to that answer.
    """

    def __init__(self, server: TreeServer, agent_id: UUID, turn: int) -> None:
        self.step = 0
        self._server = server
        self._agent_id = agent_id
        self._turn = turn

    # None of these returns. The result comes in a later turn.

    async def spawn(self, call_id: str, kind: str, task: str) -> str:
        request = SpawnAgent(**self._call(call_id), type=kind, task=task)
        return _wait(await self._server.spawn_agent(request))

    async def ask(self, call_id: str, question: str, tried: str) -> str:
        request = AskAbove(**self._call(call_id), question=question, tried=tried)
        return _wait(await self._server.ask_above(request))

    async def answer(self, call_id: str, child_id: UUID, answer: str) -> str:
        request = AnswerAgent(**self._call(call_id), child_id=child_id, answer=answer)
        return _wait(await self._server.answer_agent(request))

    def _call(self, call_id: str) -> dict[str, Any]:
        return {
            "agent_id": self._agent_id,
            "turn": self._turn,
            "step": self.step,
            "call_id": given_id(call_id),
        }


def _wait(answer: Accepted | NotAllowed) -> str:
    """Let a call wait, or tell the model why it has no effect."""
    if isinstance(answer, NotAllowed):
        raise ToolFailed(answer.reason)
    raise CallDeferred


def in_words(result: CallResult) -> str:
    """Say to the model what came back for a call."""
    match result.outcome:
        case "finished":
            return f"The agent {result.agent_id} has finished:\n{result.text}"
        case "failed":
            return f"The agent {result.agent_id} has failed.\n{result.text}"
        case "asks":
            return (
                f"The agent {result.agent_id} has a question and waits for your"
                f" answer. Use answer_agent.\n{result.text}"
            )
        case "answered":
            return f"The answer to your question:\n{result.text}"
