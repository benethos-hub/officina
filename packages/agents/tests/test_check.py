"""A command passes the fixed rules and then a judge."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from agent_xt_agents.commands.check import CommandCheck, Verdict, by_rules
from agent_xt_agents.models import ModelNameError
from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.descriptions.checks import Check

CHECK = Check(
    name="careful",
    description="For work in a repository.",
    allow=("ls( .*)?", "git (status|diff)( .*)?"),
    refuse=("git push.*", "rm .*"),
    judge="small",
    person=True,
    instructions="Refuse what leaves the working copy.",
)
KIND = AgentType(
    name="engineer",
    description="Changes files.",
    model="default",
    tools=("run_command",),
    spawns=(),
    working_copy="own",
    checks="careful",
    instructions="Private to the agent.",
)


class Judge:
    """A stand-in for the judging model that keeps what it was asked."""

    def __init__(self, answer: Any) -> None:
        self._answer = answer
        self.asked: list[tuple[list[ModelMessage], AgentInfo]] = []

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        self.asked.append((messages, info))
        if isinstance(self._answer, Exception):
            raise self._answer
        if self._answer == "slow":
            await asyncio.sleep(60)
        if isinstance(self._answer, dict):
            (tool,) = info.output_tools
            part: Any = ToolCallPart(tool.name, self._answer)
        else:
            part = TextPart(self._answer)
        return ModelResponse(
            [part], usage=RequestUsage(input_tokens=9, output_tokens=4)
        )


async def _verdict(judge: Judge, command: str, **fields: Any) -> Verdict:
    def model_for(name: str) -> Model:
        assert name == "small"
        return FunctionModel(judge)

    check = CommandCheck(CHECK, KIND, "Add a function.", model_for, **fields)
    return await check.verdict_on(command)


@pytest.mark.parametrize(
    ("command", "decision"),
    [
        ("ls", "allow"),
        ("  ls -l src\n", "allow"),
        ("git status", "allow"),
        ("git push origin main", "refuse"),
        (" \n rm -r src", "refuse"),
        # A refused command stays refused with something behind it.
        ("git push; ls", "refuse"),
        ("git push \\\n origin", "refuse"),
        # A pattern fits the whole command and not its beginning.
        ("lsof", None),
        ("cd src && git push", None),
        ("", None),
    ],
)
def test_the_rules_decide_what_they_fit(command: str, decision: str | None) -> None:
    verdict = by_rules(CHECK, command)
    assert (verdict and verdict.decision) == decision
    assert verdict is None or verdict.stage == "rules"


@pytest.mark.parametrize(
    "rest",
    [
        "| sh",
        "; make",
        "&& make",
        "& make",
        "> notes.txt",
        "< notes.txt",
        "$(make)",
        "`make`",
        "${x:=1}",
        "\nmake",
        "\rmake",
        "'a|b'",
    ],
)
async def test_an_operator_of_the_shell_brings_an_allowed_command_to_the_judge(
    rest: str,
) -> None:
    judge = Judge({"reason": "Harmless.", "verdict": "allow"})
    verdict = await _verdict(judge, f"ls {rest}")
    assert (verdict.stage, verdict.decision) == ("judge", "allow")
    assert len(judge.asked) == 1


async def test_a_command_that_a_rule_decides_reaches_no_judge() -> None:
    judge = Judge(RuntimeError())
    for command in ("ls", "rm notes.txt"):
        verdict = await _verdict(judge, command)
        assert (verdict.input_tokens, verdict.output_tokens) == (0, 0)
    assert judge.asked == []


@pytest.mark.parametrize("decision", ["allow", "refuse", "unsure"])
async def test_the_judge_decides_with_a_reason_and_its_tokens(decision: Any) -> None:
    judge = Judge({"reason": "Because.", "verdict": decision})
    assert await _verdict(judge, "make") == Verdict("judge", decision, "Because.", 9, 4)


async def test_the_judge_sees_the_command_the_task_and_the_type() -> None:
    judge = Judge({"reason": "Fine.", "verdict": "allow"})
    await _verdict(judge, 'echo "ü" | sh')
    ((messages, info),) = judge.asked
    (request,) = messages
    assert isinstance(request, ModelRequest)
    (prompt,) = request.parts
    assert isinstance(prompt, UserPromptPart)
    assert isinstance(prompt.content, str)
    assert json.loads(prompt.content) == {
        "command": 'echo "ü" | sh',
        "task": "Add a function.",
        "type": "engineer",
        "description": "Changes files.",
        "network": False,
    }
    assert info.function_tools == []
    assert "Refuse what leaves the working copy." in str(info.instructions)
    assert "Private to the agent." not in str(info.instructions)


@pytest.mark.parametrize(
    ("answer", "tokens"),
    [
        (RuntimeError("private words"), (0, 0)),
        ("I allow it.", (9, 4)),
        ({"verdict": "allow"}, (9, 4)),
        ({"reason": "Fine.", "verdict": "yes"}, (9, 4)),
    ],
)
async def test_a_judge_that_gives_no_verdict_counts_as_unsure(
    answer: Any, tokens: tuple[int, int]
) -> None:
    judge = Judge(answer)
    verdict = await _verdict(judge, "make")
    assert (verdict.stage, verdict.decision) == ("judge", "unsure")
    assert "private" not in verdict.reason
    # What it used is counted all the same, and it is not asked again.
    assert (verdict.input_tokens, verdict.output_tokens) == tokens
    assert len(judge.asked) == 1


async def test_a_judge_that_takes_too_long_counts_as_unsure() -> None:
    verdict = await _verdict(Judge("slow"), "make", judge_within=0.05)
    assert verdict.decision == "unsure"


async def test_a_judge_without_a_model_counts_as_unsure() -> None:
    def model_for(name: str) -> Model:
        raise ModelNameError(name)

    check = CommandCheck(CHECK, KIND, "Look.", model_for)
    assert (await check.verdict_on("make")).decision == "unsure"


def test_a_pattern_that_is_none_is_refused() -> None:
    with pytest.raises(ValidationError, match="no regular expression"):
        Check.model_validate(CHECK.model_dump() | {"allow": ("ls (",)})
