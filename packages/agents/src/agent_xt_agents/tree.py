"""What an agent asks of the tree it belongs to, from inside a turn."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from pydantic_ai.exceptions import CallDeferred, ToolFailed

from agent_xt_agents.reporting import given_id
from agent_xt_common.tree import Accepted, CallResult, NotAllowed, SpawnAgent


class TreeServer(Protocol):
    """Where the requests go. The connection to the server is one."""

    async def spawn_agent(self, request: SpawnAgent) -> Accepted | NotAllowed: ...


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

    async def spawn(self, call_id: str, kind: str, task: str) -> str:
        """Ask for a child. This does not return, since the result comes later."""
        request = SpawnAgent(
            agent_id=self._agent_id,
            turn=self._turn,
            step=self.step,
            call_id=given_id(call_id),
            type=kind,
            task=task,
        )
        return _wait(await self._server.spawn_agent(request))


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
