"""An agent has the tools of its type, and its answers become a result."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agent_xt_agents.agent import Surroundings, build_agent
from agent_xt_agents.tree import Tree
from agent_xt_common.agent_types import AgentType, Tool
from agent_xt_common.turns import TypeChoice


def _type(*tools: Tool) -> AgentType:
    return AgentType(
        name="reader",
        description="Reads files.",
        model="small",
        tools=tools,
        spawns=(),
        adviser=None,
        instructions="Read what the task needs.",
    )


def _around(directory: Path) -> Surroundings:
    no_server: Any = None
    return Surroundings(directory, Tree(no_server, uuid4(), 1))


HELPER = (TypeChoice(name="helper", description="Helps."),)


async def _call(tool: str, arguments: dict[str, str], directory: Path) -> str:
    """Let an agent with every tool call one and return what it said."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(f"{last.outcome}: {last.content}")])
        return ModelResponse([ToolCallPart(tool, arguments)])

    agent = build_agent(
        _type("read_file", "list_folder"), HELPER, FunctionModel(answer)
    )
    return str((await agent.run("Look.", deps=_around(directory))).output)


@pytest.mark.parametrize(
    ("tool", "path", "said"),
    [
        ("read_file", "notes.txt", "success: three words here"),
        ("read_file", "../x", "failed: ../x is outside the working directory."),
        ("list_folder", ".", "success: notes.txt"),
        ("list_folder", "../x", "failed: ../x is outside the working directory."),
    ],
)
async def test_the_tool_of_a_type_answers_the_model(
    tool: str, path: str, said: str, tmp_path: Path
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    assert await _call(tool, {"path": path}, tmp_path) == said


@pytest.mark.parametrize(
    ("tool", "arguments", "said"),
    [
        ("spawn_agent", {"type": "helper", "task": " "}, "The task is empty."),
        (
            "ask_above",
            {"question": "a" * 16_001, "tried": "all"},
            "The question is longer than 16000 characters.",
        ),
        (
            "ask_above",
            {"question": "Why?", "tried": ""},
            "The text on what you tried is empty.",
        ),
        ("answer_agent", {"agent_id": "a", "answer": ""}, "The answer is empty."),
        (
            "answer_agent",
            {"agent_id": "a", "answer": "So."},
            "The id of the agent is not valid.",
        ),
    ],
)
async def test_a_text_that_does_not_fit_is_not_sent(
    tool: str, arguments: dict[str, str], said: str, tmp_path: Path
) -> None:
    assert await _call(tool, arguments, tmp_path) == f"failed: {said}"


async def test_an_agent_has_the_tools_of_its_type(tmp_path: Path) -> None:
    """Every agent can ask the level above."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        names = [tool.name for tool in info.function_tools]
        return ModelResponse([TextPart(" ".join(names))])

    agent = build_agent(_type("list_folder"), (), FunctionModel(answer))
    result = await agent.run("a task", deps=_around(tmp_path))
    assert result.output == "list_folder ask_above"


async def test_the_model_gets_the_instructions_of_the_type(tmp_path: Path) -> None:
    given: list[str | None] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        given.extend(
            one.instructions for one in messages if isinstance(one, ModelRequest)
        )
        return ModelResponse([TextPart("done")])

    agent = build_agent(_type(), (), FunctionModel(answer))
    assert agent.name == "reader"
    await agent.run("a task", deps=_around(tmp_path))
    assert given == ["Read what the task needs."]


async def test_an_agent_that_may_spawn_sees_what_it_can_choose(tmp_path: Path) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        names = [tool.name for tool in info.function_tools]
        assert names == ["ask_above", "spawn_agent", "answer_agent"]
        assert "- helper: Helps." in str(info.instructions)
        return ModelResponse([TextPart("done")])

    agent = build_agent(_type(), HELPER, FunctionModel(answer))
    await agent.run("a task", deps=_around(tmp_path))
