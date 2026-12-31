"""The tools for the memory hand the points of an agent to the server."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.messaging.console import Done
from benethos_officina_common.messaging.memory import AskMemory
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.memory import (
    ask_about_point,
    change_point,
    leave_points,
    list_points,
    mark_out_of_date,
    mark_point,
    read_child,
    read_point,
    search_memory,
    set_outcome,
    take_back_point,
    take_in_point,
)
from benethos_officina_worker.tools.surroundings import Surroundings

EVIDENCE = [{"sort": "file", "text": "fees.py:12"}]
OUTCOME = {"point": 7, "outcome": "settled"}
CHILD = "5f0c1f0e-0000-4000-8000-000000000001"
STRUCK = "made-up-credential"


class MemoryServer:
    def __init__(self, answer: Done | NotAllowed) -> None:
        self.asked: list[AskMemory] = []
        self._answer = answer

    async def ask_memory(self, request: AskMemory) -> Done | NotAllowed:
        self.asked.append(request)
        return self._answer


async def _call(server: Any, name: str, given: dict[str, Any]) -> tuple[str, str]:
    """Let a model call one tool. Return how that went and what it said."""
    back: list[ToolReturnPart] = []

    def answer(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        back.extend(
            one for one in messages[-1].parts if isinstance(one, ToolReturnPart)
        )
        if back:
            return ModelResponse([TextPart("done")])
        return ModelResponse([ToolCallPart(name, given, "a")])

    tree = Tree(server, uuid4(), 1)
    tree.step = 2
    around = Surroundings(
        Path(), tree, strike=lambda text: text.replace(STRUCK, "[struck]")
    )
    agent = Agent(
        FunctionModel(answer),
        deps_type=Surroundings,
        tools=[
            mark_point,
            change_point,
            take_back_point,
            search_memory,
            list_points,
            read_point,
            read_child,
            take_in_point,
            leave_points,
            set_outcome,
            mark_out_of_date,
            ask_about_point,
        ],
    )
    await agent.run("Go.", deps=around)
    return back[0].outcome, str(back[0].content)


MARKED = {
    "kind": "fact",
    "text": "The fee is rounded up.",
    "reason": "Tests need it.",
    "line": "Read before you change a fee.",
}


@pytest.mark.parametrize(
    ("name", "given", "asked"),
    [
        (
            "mark_point",
            MARKED | {"evidence": EVIDENCE, "corrects": 7},
            {
                "kind": "mark_point",
                "point_kind": "fact",
                "text": "The fee is rounded up.",
                "line": "Read before you change a fee.",
                "reason": "Tests need it.",
                "evidence": EVIDENCE,
                "corrects": 7,
            },
        ),
        (
            "change_point",
            {"point": 7, "text": "Another text.", "line": "Read it\n first."},
            {
                "kind": "change_point",
                "point": 7,
                "text": "Another text.",
                "line": "Read it first.",
                "reason": None,
                "evidence": None,
            },
        ),
        (
            "take_back_point",
            {"point": 7, "reason": "It was wrong."},
            {"kind": "take_back_point", "point": 7, "reason": "It was wrong."},
        ),
        (
            "search_memory",
            {"words": "parking fee"},
            {"kind": "search_memory", "words": "parking fee"},
        ),
        (
            "list_points",
            {"level": "project", "kind": "fact"},
            {
                "kind": "list_points",
                "level": "project",
                "point_kind": "fact",
                "after": None,
            },
        ),
        ("read_point", {"point": 7}, {"kind": "read_point", "point": 7}),
        (
            "read_child",
            {"agent_id": CHILD, "after": 9},
            {"kind": "read_child", "child": CHILD, "after": 9},
        ),
        (
            "take_in_point",
            {"point": 7, "text": "Shorter."},
            {
                "kind": "take_in_point",
                "point": 7,
                "text": "Shorter.",
                "line": None,
                "reason": "",
                "replaces": None,
            },
        ),
        (
            "leave_points",
            {"points": [7, 8], "reason": "Known."},
            {"kind": "leave_points", "points": [7, 8], "reason": "Known."},
        ),
        (
            "mark_out_of_date",
            {"point": 7, "reason": "Two gates now."},
            {"kind": "mark_out_of_date", "point": 7, "reason": "Two gates now."},
        ),
        (
            "ask_about_point",
            {"point": 7, "question": "Which one holds?", "against": 3},
            {
                "kind": "ask_about_point",
                "point": 7,
                "text": "Which one holds?",
                "against": 3,
                "against_instructions": False,
            },
        ),
        (
            "set_outcome",
            {"point": 7, "outcome": "settled", "reason": "Mended."},
            {
                "kind": "set_outcome",
                "point": 7,
                "outcome": "settled",
                "reason": "Mended.",
            },
        ),
    ],
)
async def test_a_tool_asks_the_server(
    name: str, given: dict[str, Any], asked: dict[str, Any]
) -> None:
    server = MemoryServer(Done(text="Point 7."))
    assert await _call(server, name, given) == ("success", "Point 7.")
    (request,) = server.asked
    assert request.request.model_dump(mode="json") == asked
    assert (request.step, request.turn, request.call_id) == (2, 1, "a")


async def test_no_point_to_leave_is_no_mistake() -> None:
    """A model that decided on every point can still call the tool."""
    server = MemoryServer(Done(text=""))
    given = {"points": [], "reason": ""}
    outcome, said = await _call(server, "leave_points", given)
    assert (outcome, said) == ("success", "You named no point, so nothing was left.")
    assert server.asked == []


async def test_a_refusal_reaches_the_model() -> None:
    server = MemoryServer(NotAllowed(reason="You marked too many."))
    assert await _call(server, "mark_point", MARKED) == (
        "failed",
        "You marked too many.",
    )


@pytest.mark.parametrize(
    ("name", "given", "reason"),
    [
        ("mark_point", MARKED | {"text": " "}, "The text is empty."),
        ("mark_point", MARKED | {"text": "a" * 601}, "longer than 600"),
        ("mark_point", MARKED | {"reason": "a" * 401}, "longer than 400"),
        ("mark_point", MARKED | {"evidence": EVIDENCE * 6}, "at most 5 things"),
        ("mark_point", MARKED | {"text": f"It is {STRUCK}."}, "holds the credential"),
        ("mark_point", MARKED | {"line": " "}, "The line is empty."),
        ("mark_point", MARKED | {"line": "a" * 121}, "longer than 120"),
        ("mark_point", MARKED | {"line": f"For {STRUCK}."}, "holds the credential"),
        ("change_point", {"point": 7, "line": STRUCK}, "holds the credential"),
        ("take_in_point", {"point": 7, "line": STRUCK}, "holds the credential"),
        ("change_point", {"point": 0, "text": "a"}, "The point is not valid."),
        ("change_point", {"point": 7, "reason": STRUCK}, "holds the credential"),
        ("take_back_point", {"point": 7, "reason": STRUCK}, "holds the credential"),
        ("take_in_point", {"point": 7, "text": "a" * 601}, "longer than 600"),
        ("leave_points", {"points": [7], "reason": " "}, "The reason is empty."),
        ("set_outcome", OUTCOME | {"reason": STRUCK}, "holds the credential"),
        ("search_memory", {"words": " "}, "The search is empty."),
        ("read_child", {"agent_id": "the reader"}, "The id of the agent is not valid."),
    ],
)
async def test_what_does_not_fit_is_not_sent(
    name: str, given: dict[str, Any], reason: str
) -> None:
    server = MemoryServer(Done(text=""))
    outcome, said = await _call(server, name, given)
    assert outcome == "failed"
    assert reason in said
    assert server.asked == []
