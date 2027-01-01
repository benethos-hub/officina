"""The calls of an agent that the server answers, and not its worker."""

from __future__ import annotations

from typing import Any, Protocol, TypeVar
from uuid import UUID

from pydantic import ValidationError
from pydantic_ai.exceptions import ApprovalRequired, CallDeferred, ToolFailed

from benethos_officina_common.messaging.console import AskConsole, Done
from benethos_officina_common.messaging.memory import AskMemory
from benethos_officina_common.messaging.tree import (
    Accepted,
    AskVerdict,
    CallResult,
    NotAllowed,
    SendMessage,
    SpawnAgent,
    TreeCall,
)
from benethos_officina_common.texts import cut_name, cut_text

Request = TypeVar("Request", bound=TreeCall)


class TreeServer(Protocol):
    """Where the requests go. The connection to the server is one."""

    async def spawn_agent(self, request: SpawnAgent) -> Accepted | NotAllowed: ...

    async def send_message(self, request: SendMessage) -> Accepted | NotAllowed: ...

    async def ask_verdict(self, request: AskVerdict) -> Accepted | NotAllowed: ...

    async def ask_console(self, request: AskConsole) -> Done | NotAllowed: ...

    async def ask_memory(self, request: AskMemory) -> Done | NotAllowed: ...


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

    # None of these three returns. The result comes in a later turn.

    async def spawn(
        self,
        call_id: str,
        kind: str,
        task: str,
        workflow: str | None,
        begins_from: UUID | None,
    ) -> str:
        fields = {
            "type": kind,
            "task": task,
            "workflow": workflow,
            "begins_from": begins_from,
        }
        request = self._request(SpawnAgent, call_id, fields)
        return _wait(await self._server.spawn_agent(request))

    async def send(self, call_id: str, message: dict[str, Any]) -> str:
        """Send a message of any kind to the level above or below."""
        request = self._request(SendMessage, call_id, {"message": message})
        return _wait(await self._server.send_message(request))

    async def ask_verdict(self, call_id: str, command: str, reason: str) -> str:
        """Let a person decide on a command of the shell."""
        fields = {"command": command, "reason": cut_text(reason).text}
        request = self._request(AskVerdict, call_id, fields)
        answer = await self._server.ask_verdict(request)
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        raise ApprovalRequired

    async def ask_console(
        self, call_id: str, kind: str, **fields: str | int | None
    ) -> str:
        """Ask for something outside the tree. The server answers at once."""
        asked = {"request": {"kind": kind, **fields}}
        request = self._request(AskConsole, call_id, asked)
        return _said(await self._server.ask_console(request))

    async def ask_memory(self, call_id: str, kind: str, **fields: Any) -> str:
        """Ask something of the memory. The server answers at once."""
        asked = {"request": {"kind": kind, **fields}}
        request = self._request(AskMemory, call_id, asked)
        return _said(await self._server.ask_memory(request))

    async def undecided(self) -> str:
        """List the points from below that the agent did not decide on.

        The text is empty when there are none.
        """
        fields = {"request": {"kind": "list_undecided"}}
        request = self._request(AskMemory, "undecided", fields)
        answer = await self._server.ask_memory(request)
        return answer.text if isinstance(answer, Done) else ""

    def _request(
        self, form: type[Request], call_id: str, fields: dict[str, Any]
    ) -> Request:
        """Build a request, or tell the model what the contract refuses."""
        call = {
            "agent_id": self._agent_id,
            "turn": self._turn,
            "step": self.step,
            "call_id": given_id(call_id),
        }
        try:
            return form.model_validate(call | fields)
        except ValidationError as error:
            first = error.errors(include_input=False, include_url=False)[0]
            raise ToolFailed(f"The {first['loc'][-1]} is not valid.") from None


def _said(answer: Done | NotAllowed) -> str:
    """Return what the server said, or tell the model why nothing was done."""
    if isinstance(answer, NotAllowed):
        raise ToolFailed(answer.reason)
    return answer.text


def _wait(answer: Accepted | NotAllowed) -> str:
    """Let a call wait, or tell the model why it has no effect."""
    if isinstance(answer, NotAllowed):
        raise ToolFailed(answer.reason)
    raise CallDeferred


def in_words(result: CallResult) -> str:
    """Say to the model what came back for a call."""
    match result.outcome:
        case "finished":
            said = f"The agent {result.agent_id} has finished:\n{result.text}"
            return _with_points(said, result.points)
        case "failed":
            said = f"The agent {result.agent_id} has failed.\n{result.text}"
            return _with_points(said, result.points)
        case "asks":
            return (
                f"The agent {result.agent_id} has a question and waits for your"
                f" answer. Use answer_agent.\n{result.text}"
            )
        case "answered":
            return f"The answer to your question:\n{result.text}"
        case "allowed":
            return "A person allowed the command."
        case "refused":
            return "A person refused the command. It did not run."


def _with_points(said: str, points: str | None) -> str:
    return said if points is None else f"{said}\n\n{points}"


def given_id(given: str) -> str:
    """Bring the id of a call into the form of the contract.

    The model chooses it. The call and its result go the same way, so both
    carry the same id.
    """
    return cut_name(given.strip()) or "none"
