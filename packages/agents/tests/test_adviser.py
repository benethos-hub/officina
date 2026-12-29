"""An agent asks a larger model, which sees the question and nothing else."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import UsageLimits

from agent_xt_agents.agent import Surroundings, build_agent
from agent_xt_agents.command import agent_builder
from agent_xt_agents.settings import Settings
from agent_xt_agents.tree import Tree
from agent_xt_common.agent_types import AgentType
from agent_xt_common.turns import Briefing

Ask = Callable[..., Any]

READER = AgentType(
    name="reader",
    description="Reads.",
    model="small",
    tools=("read_file",),
    spawns=(),
    adviser="larger",
    instructions="Private instructions.",
)
BRIEFING = Briefing(
    turn=1,
    went_on=None,
    type=READER,
    task="A private task.",
    last_step=0,
    last_seq=0,
    confirm_within=30,
    max_requests=50,
    spawns=(),
    workflows=(),
    workflow=None,
    results=None,
)


@pytest.fixture
def ask(tmp_path: Path) -> Ask:
    """Let an agent ask a larger model. Return what the tool said."""

    async def ask(
        question: str, larger: Callable[..., ModelResponse], limit: int = 50
    ) -> str:
        def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            assert "ask_model" in [tool.name for tool in info.function_tools]
            last = messages[-1].parts[-1]
            if isinstance(last, ToolReturnPart):
                return ModelResponse([TextPart(f"{last.outcome}: {last.content}")])
            return ModelResponse([ToolCallPart("ask_model", {"question": question})])

        agent = build_agent(BRIEFING, FunctionModel(answer), FunctionModel(larger))
        no_server: Any = None
        around = Surroundings(tmp_path, Tree(no_server, uuid4(), 1))
        limits = UsageLimits(request_limit=limit)
        result = await agent.run(BRIEFING.task, deps=around, usage_limits=limits)
        return str(result.output)

    return ask


async def test_the_larger_model_sees_the_question_alone(ask: Ask) -> None:
    seen: list[ModelMessage] = []

    def larger(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert info.function_tools == []
        assert not info.instructions
        seen.extend(messages)
        return ModelResponse([TextPart("Use the first one.")])

    assert await ask("Which one?", larger) == "success: Use the first one."
    (message,) = seen
    (part,) = message.parts
    assert isinstance(part, UserPromptPart)
    assert part.content == "Which one?"


async def test_an_agent_goes_on_when_the_larger_model_fails(ask: Ask) -> None:
    def broken(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(429, "larger", {"private": "words"})

    def silent(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse([TextPart("")])

    said = await ask("Which one?", broken)
    assert said == "failed: The larger model did not answer: ModelHTTPError."
    said = await ask("Which one?", silent)
    assert said == "failed: The larger model gave an empty answer."


async def test_an_empty_question_is_not_sent(ask: Ask) -> None:
    def larger(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise AssertionError("asked")

    assert await ask(" ", larger) == "failed: The question is empty."


@pytest.mark.parametrize(("limit", "asked"), [(1, 0), (2, 1)])
async def test_a_question_counts_as_a_request_of_the_turn(
    limit: int, asked: int, ask: Ask
) -> None:
    questions: list[ModelMessage] = []

    def larger(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        questions.extend(messages)
        return ModelResponse([TextPart("Yes.")])

    # The agent has no request left for what it would do with the answer.
    with pytest.raises(UsageLimitExceeded):
        await ask("Which one?", larger, limit)
    assert len(questions) == asked


async def test_the_type_says_which_model_is_the_adviser(
    variables: None, tmp_path: Path
) -> None:
    built: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        names = [tool.name for tool in info.function_tools]
        return ModelResponse([TextPart(" ".join(names))])

    def build_model(name: str, settings: Settings) -> Model:
        built.append(name)
        return FunctionModel(answer)

    build = agent_builder(Settings(), build_model)
    alone = READER.model_copy(update={"adviser": None})
    no_server: Any = None
    around = Surroundings(tmp_path, Tree(no_server, uuid4(), 1))
    for kind, names in (
        (alone, ["small"]),
        (READER, ["small", "larger"]),
    ):
        agent = build(BRIEFING.model_copy(update={"type": kind}))
        output = str((await agent.run("a task", deps=around)).output)
        assert ("ask_model" in output) == (kind.adviser is not None)
        assert sorted(built) == sorted(names)
