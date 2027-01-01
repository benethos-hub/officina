"""The coordinator of a project ends its run with an answer and a summary."""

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
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import FOLDING_TOOLS, AgentType
from benethos_officina_common.messaging.console import (
    AskConsole,
    ConsoleBriefing,
    Done,
    Mode,
    SummarizeConversation,
    SummarizeRun,
)
from benethos_officina_common.messaging.memory import (
    AskMemory,
    MarkPoint,
    PointKind,
    WriteNote,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.agent import build_agent
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.surroundings import Surroundings
from given_messages import given, usual

ANSWER = "I counted nine. Shall I count the bicycles?"
CONSOLE = given(
    ConsoleBriefing,
    place=1,
    conversation=None,
    folds=False,
    summary_size=20,
    notices=None,
    overview="No thread is open.",
    papers=(),
    results=Mode.AUTO,
    questions=Mode.AUTO,
)


class Server:
    """Keeps what it is asked and refuses a summary over 20 characters."""

    def __init__(self) -> None:
        self.asked: list[AskConsole | AskMemory] = []

    async def ask_console(self, request: AskConsole) -> Done | NotAllowed:
        self.asked.append(request)
        asked = request.request
        summaries = SummarizeRun | SummarizeConversation
        if isinstance(asked, summaries) and len(asked.text) > 20:
            return NotAllowed(reason="The summary has too many characters.")
        return Done(text="Done.")

    async def ask_memory(self, request: AskMemory) -> Done:
        self.asked.append(request)
        return Done(text="Point 1 is kept.")


def _briefing(**fields: Any) -> Briefing:
    known: dict[str, Any] = {
        "type": given(
            AgentType,
            name="coordinator",
            description="Leads.",
            model="strong",
            tools=("write_note",),
            spawns=(),
            instructions="Lead the project.",
        ),
        "instructions": None,
        "thread_branch": None,
        "lacks_repository": False,
        "project_id": None,
        "spawns": (),
        "workflows": (),
        "workflow": None,
        "console": CONSOLE,
    }
    return Briefing.model_construct(**usual(Briefing, **known | fields))


def _end(summary: str, call_id: str = "end") -> ToolCallPart:
    given = {"answer": ANSWER, "summary": summary}
    return ToolCallPart("end_run", given, tool_call_id=call_id)


async def _run(
    server: Any, briefing: Briefing, *answers: list[Any]
) -> tuple[str, list[ModelMessage]]:
    """Let a model give its answers one after another. Return what came of it."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        done = sum(isinstance(one, ModelResponse) for one in messages)
        return ModelResponse(answers[done])

    tree = Tree(server, uuid4(), 1)
    tree.step = 2
    agent = build_agent(briefing, FunctionModel(answer))
    ended = await agent.run("Count.", deps=Surroundings(Path(), tree))
    return str(ended.output), ended.all_messages()


async def test_a_run_ends_with_an_answer_and_a_summary_in_one_request() -> None:
    server = Server()
    note = ToolCallPart("write_note", {"text": "Cars."}, "note")
    ended, messages = await _run(server, _briefing(), [note, _end("Nine cars.")])
    assert ended == ANSWER
    assert sum(isinstance(one, ModelResponse) for one in messages) == 1
    # The note beside it is written, and before the summary.
    assert [one.request for one in server.asked] == [
        WriteNote(text="Cars."),
        SummarizeRun(text="Nine cars."),
    ]
    assert (server.asked[1].step, server.asked[1].call_id) == (2, "end")


@pytest.mark.parametrize(
    ("refused", "why"),
    [("a" * 21, "too many characters"), (" ", "The summary is empty.")],
)
async def test_a_summary_that_is_refused_is_written_anew(
    refused: str, why: str
) -> None:
    ended, messages = await _run(
        Server(), _briefing(), [_end(refused)], [_end("Nine cars.", "again")]
    )
    assert ended == ANSWER
    told = messages[2]
    assert isinstance(told, ModelRequest)
    assert why in str(told.parts[0].content)


async def test_an_answer_is_not_lost_when_no_summary_fits() -> None:
    server = Server()
    calls = [[_end("a" * 21, str(number))] for number in range(9)]
    ended, _ = await _run(server, _briefing(), *calls)
    assert ended == ANSWER
    assert len(server.asked) == 5


async def test_a_plain_answer_ends_a_run_too() -> None:
    server = Server()
    assert (await _run(server, _briefing(), [TextPart(ANSWER)]))[0] == ANSWER
    assert server.asked == []


def _fold(summary: str, call_id: str) -> ToolCallPart:
    return ToolCallPart("end_fold", {"summary": summary}, tool_call_id=call_id)


async def test_a_run_that_folds_ends_with_the_summary_of_the_conversation() -> None:
    server = Server()
    folds = _briefing(console=CONSOLE.model_copy(update={"folds": True}))
    ended, _ = await _run(server, folds, [_fold("a" * 21, "1")], [_fold("Cars.", "2")])
    assert ended == "The summary of the conversation is written."
    assert server.asked[-1].request == SummarizeConversation(text="Cars.")
    # When none fits, the run ends all the same, and nothing is folded.
    calls = [[_fold("a" * 21, str(number))] for number in range(9)]
    ended, _ = await _run(server, folds, *calls)
    assert ended.startswith("Nothing was folded.")


async def test_a_run_that_folds_marks_a_point_before_it_ends() -> None:
    server = Server()
    point = {
        "kind": "decision",
        "text": "Use euros.",
        "reason": "The person said so.",
        "line": "Read before you name a price.",
    }
    calls = [ToolCallPart("mark_point", point, "point"), _fold("Cars.", "end")]
    folds = _briefing(console=CONSOLE.model_copy(update={"folds": True}))
    kind = folds.type.model_copy(update={"tools": tuple(FOLDING_TOOLS)})
    ended, _ = await _run(server, folds.model_copy(update={"type": kind}), calls)
    assert ended == "The summary of the conversation is written."
    marked, summary = [one.request for one in server.asked]
    assert isinstance(marked, MarkPoint)
    assert (marked.point_kind, marked.text) == (PointKind.DECISION, "Use euros.")
    assert summary == SummarizeConversation(text="Cars.")


async def test_a_run_that_folds_asks_nobody_and_ends_in_no_other_way() -> None:
    seen: list[AgentInfo] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(info)
        return ModelResponse([_fold("Cars.", "1")])

    server: Any = Server()
    console = CONSOLE.model_copy(update={"folds": True})
    folds = _briefing(console=console).model_copy(update={"memory": "The memory."})
    agent = build_agent(folds, FunctionModel(answer))
    tree = Tree(server, uuid4(), 1)
    tree.step = 2
    await agent.run("Fold.", deps=Surroundings(Path(), tree))
    (info,) = seen
    assert [one.name for one in info.function_tools] == ["write_note"]
    assert [one.name for one in info.output_tools] == ["end_fold"]
    assert not info.allow_text_output
    assert "at most 20 characters" in str(info.instructions)
    assert "The memory." not in str(info.instructions)


async def test_only_a_coordinator_ends_this_way() -> None:
    seen: list[tuple[list[str], str]] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        names = [one.name for one in info.output_tools]
        seen.append((names, str(info.instructions)))
        return ModelResponse([TextPart("So.")])

    for console in (CONSOLE, None):
        agent = build_agent(_briefing(console=console), FunctionModel(answer))
        no_server: Any = None
        around = Surroundings(Path(), Tree(no_server, uuid4(), 1))
        await agent.run("Count.", deps=around)
    (first, said), (second, not_said) = seen
    assert (first, second) == (["end_run"], [])
    assert "a summary of the run with at most 20 characters" in said
    assert "end_run" not in not_said
