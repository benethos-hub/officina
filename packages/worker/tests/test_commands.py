"""A command passes the check and runs in the container of the working copy."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.shared.containers import Ended
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.commands import MAX_COMMAND, in_words, run_command
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.turns.agent import build_agent
from given_messages import given, usual


class Commands:
    """Stands in for the check and the container."""

    within = 300.0
    asks_person = False

    def __init__(self, decision: Any = "allow") -> None:
        self._decision = decision
        self.checked: list[str] = []
        self.ran: list[str] = []
        self._running = 0

    async def check(
        self, call_id: str, command: str, skills: tuple[str, ...] = ()
    ) -> Verdict:
        self.checked.append(command)
        return Verdict("judge", self._decision, "Because.")

    async def run(self, call_id: str, command: str) -> Ended:
        assert not self._running, "two commands run at the same time"
        self._running += 1
        await asyncio.sleep(0.01)
        self._running -= 1
        self.ran.append(command)
        return Ended(0, "words\n")


async def _call(commands: Commands | None, *lines: str) -> list[str]:
    """Let an agent run commands in one answer and return what it was told."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        last = messages[-1].parts
        if any(isinstance(part, ToolReturnPart) for part in last):
            told.extend(
                str(part.content) for part in last if isinstance(part, ToolReturnPart)
            )
            return ModelResponse([TextPart("Done.")])
        return ModelResponse(
            [ToolCallPart("run_command", {"command": line}) for line in lines]
        )

    told: list[str] = []
    kind = given(
        AgentType,
        name="engineer",
        description="Changes files.",
        model="default",
        tools=("run_command",),
        spawns=(),
        workplace="own",
        checks="careful",
        instructions="Work.",
    )
    briefing = Briefing.model_construct(
        **usual(
            Briefing,
            type=kind,
            instructions=None,
            thread_branch=None,
            lacks_repository=False,
            project_id=None,
            spawns=(),
            workflows=(),
            workflow=None,
            console=None,
        )
    )
    no_server: Any = None
    around = Surroundings(Parts(Path()), Tree(no_server, uuid4(), 1), commands=commands)
    await build_agent(briefing, FunctionModel(answer)).run("Look.", deps=around)
    return told


async def test_a_command_that_is_allowed_runs() -> None:
    commands = Commands()
    (told,) = await _call(commands, "make test")
    assert told == "The command ended with exit code 0.\nwords"
    assert commands.checked == commands.ran == ["make test"]


@pytest.mark.parametrize("decision", ["refuse", "unsure"])
async def test_a_command_that_is_not_allowed_does_not_run(decision: str) -> None:
    commands = Commands(decision)
    (told,) = await _call(commands, "make test")
    assert "did not run. Because." in told
    assert commands.ran == []


@pytest.mark.parametrize("command", [" ", "a" * (MAX_COMMAND + 1), "ls \x00", "\ud800"])
async def test_a_command_that_cannot_be_checked_is_refused(command: str) -> None:
    commands = Commands()
    context: Any = SimpleNamespace(deps=SimpleNamespace(commands=commands))
    with pytest.raises(ToolFailed):
        await run_command(context, command)
    assert commands.checked == []


async def test_a_worker_without_containers_says_so() -> None:
    (told,) = await _call(None, "make test")
    assert "This worker cannot run commands." in told


async def test_the_commands_of_one_answer_run_one_after_another() -> None:
    commands = Commands()
    assert len(await _call(commands, "one", "two", "three")) == 3
    assert commands.ran == ["one", "two", "three"]


@pytest.mark.parametrize(
    ("ended", "words"),
    [
        (Ended(2, ""), "exit code 2. It wrote nothing."),
        (Ended(124, "a", too_long=True), "ended after 300 seconds.\na"),
        (Ended(-9, "a", too_much=True), "was not read to the end.\na"),
        (Ended(141, "a", too_long=True), "ended after 300 seconds.\na"),
        (Ended(141, "a"), "What stands behind the pipe with `&&` did not run.\na"),
        (Ended(0, "a\x00b"), "0.\na\ufffdb"),
    ],
)
def test_the_model_is_told_how_a_command_ended(ended: Ended, words: str) -> None:
    assert in_words(ended, 300.0).endswith(words)
