"""The agent calls its tool and ends with a result."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from agent_xt_agents.agent import UnknownTypeError, agent_for, build_agent


def _reading(path: str) -> FunctionModel:
    """A stand-in that reads a file and answers with what the tool said."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert [tool.name for tool in info.function_tools] == ["read_file"]
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(f"{last.outcome}: {last.content}")])
        return ModelResponse([ToolCallPart("read_file", {"path": path})])

    return FunctionModel(answer)


async def test_the_agent_reads_a_file_and_ends_with_a_result(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    result = await build_agent(_reading("notes.txt")).run("Read it.", deps=tmp_path)
    assert result.output == "success: three words here"


async def test_the_model_learns_why_a_file_is_refused(tmp_path: Path) -> None:
    result = await build_agent(_reading("../x")).run("Read it.", deps=tmp_path)
    assert result.output == "failed: ../x is outside the working directory."


def test_a_type_that_the_worker_does_not_know_is_an_error() -> None:
    assert agent_for("reader", TestModel()).name == "reader"
    with pytest.raises(UnknownTypeError, match="type writer"):
        agent_for("writer", TestModel())
