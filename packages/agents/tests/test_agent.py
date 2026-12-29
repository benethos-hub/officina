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


async def _call(tool: Tool, path: str, directory: Path) -> str:
    """Let an agent call a tool and return what the tool said."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert [known.name for known in info.function_tools] == [tool]
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(f"{last.outcome}: {last.content}")])
        return ModelResponse([ToolCallPart(tool, {"path": path})])

    agent = build_agent(_type(tool), (), FunctionModel(answer))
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
    tool: Tool, path: str, said: str, tmp_path: Path
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    assert await _call(tool, path, tmp_path) == said


async def test_the_model_gets_the_instructions_of_the_type(tmp_path: Path) -> None:
    given: list[str | None] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert info.function_tools == []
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
        assert [tool.name for tool in info.function_tools] == ["spawn_agent"]
        assert "- helper: Helps." in str(info.instructions)
        return ModelResponse([TextPart("done")])

    choices = (TypeChoice(name="helper", description="Helps."),)
    agent = build_agent(_type(), choices, FunctionModel(answer))
    await agent.run("a task", deps=_around(tmp_path))
