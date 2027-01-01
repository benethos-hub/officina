"""An agent sorts the memory of a project by subject, and the next one gets that text.

The server, the worker and the types of the example are real. A stand-in takes the
place of every model.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable, Generator
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.console import Done
from benethos_officina_common.messaging.memory import (
    MAX_SUBJECTS,
    AskMemory,
    Subject,
    WriteDirectory,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.agent import build_agent
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.ending import end_directory
from benethos_officina_worker.tools.surroundings import Surroundings
from given_messages import usual

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
Call = tuple[str, dict[str, Any]]
Play = Generator[list[Call] | str, str]
MakeCast = Callable[[list[Callable[[str], Play]]], Any]

TASK = "End your run with end_directory."
# A model can say of what it leaves out that it is null.
FEES = {
    "name": "Fees",
    "says": "How they are rounded.",
    "words": "fees",
    "entries": None,
}


class Server:
    """Refuses a directory of more than one subject."""

    def __init__(self) -> None:
        self.asked: list[AskMemory] = []

    async def ask_memory(self, request: AskMemory) -> Done | NotAllowed:
        self.asked.append(request)
        asked = request.request
        if isinstance(asked, WriteDirectory) and len(asked.subjects) > 1:
            return NotAllowed(reason="The directory has 200 characters.")
        return Done(text="The directory is written.")


async def _sort(server: Any, *answers: dict[str, Any]) -> tuple[str, set[str]]:
    """Let a model end its run. Return what came of it and the tools it had."""
    tools: set[str] = set()

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert "repository" not in str(info.instructions)
        tools.update(one.name for one in (*info.function_tools, *info.output_tools))
        done = sum(isinstance(one, ModelResponse) for one in messages)
        return ModelResponse([ToolCallPart("end_directory", answers[done], f"c{done}")])

    briefing = Briefing.model_construct(
        **usual(
            Briefing,
            type=AgentType(
                name="directory-writer",
                description="Sorts.",
                model="small",
                memory="none",
                tools=(),
                spawns=(),
                instructions="Sort the entries.",
            ),
            instructions=None,
            thread_branch=None,
            lacks_repository=True,
            project_id=None,
            spawns=(),
            workflows=(),
            workflow=None,
            console=None,
            ends="directory",
        )
    )
    agent = build_agent(briefing, FunctionModel(answer))
    tree = Tree(server, uuid4(), 1)
    tree.step = 2
    ended = await agent.run("Sort.", deps=Surroundings(Path(), tree))
    return str(ended.output), tools


async def test_the_writer_ends_with_its_directory_and_has_no_other_tool() -> None:
    server = Server()
    gates = {"name": "Gates", "says": "When they close.", "entries": [3, 7]}
    ended, tools = await _sort(server, {"subjects": [gates]})
    assert ended == "The directory is written."
    assert tools == {"end_directory"}
    (asked,) = server.asked
    subject = Subject(name="Gates", says="When they close.", entries=(3, 7))
    assert asked.request == WriteDirectory(subjects=(subject,))


async def test_a_directory_that_is_refused_is_written_anew() -> None:
    server = Server()
    ended, _ = await _sort(
        server,
        {"subjects": [FEES, FEES]},
        # The form of a subject is checked before the server is asked.
        {"subjects": [{"name": "Fees"}]},
        {"subjects": [FEES]},
    )
    assert ended == "The directory is written."
    assert [one.call_id for one in server.asked] == ["c0", "c2"]


async def test_a_run_fails_when_no_directory_holds() -> None:
    with pytest.raises(UnexpectedModelBehavior):
        await _sort(Server(), *[{"subjects": [FEES, FEES]}] * 9)


def test_the_tool_names_the_limit_of_the_subjects() -> None:
    assert f"at most {MAX_SUBJECTS}," in str(end_directory.__doc__)


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return Path(__file__).resolve().parents[3] / "config"


async def test_the_next_agent_gets_the_directory_and_the_costs_name_the_project(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    tmp_path: Path,
    make_cast: MakeCast,
) -> None:
    told: dict[str, str] = {}

    def sorts(text: str) -> Play:
        told["writer"] = text
        numbers = [int(one) for one in re.findall(r"- (\d+), convention", text)]
        gates = {"name": "Gates", "says": "When they close", "entries": numbers[:1]}
        # The first one names an entry that does not exist.
        wrong = gates | {"entries": [999_999]}
        said = yield [("end_directory", {"subjects": [FEES, wrong]})]
        assert "999999" in said
        yield [("end_directory", {"subjects": [FEES, gates]})]

    def reads(text: str) -> Play:
        told["reader"] = text
        yield "They are rounded up."

    line = await open_line(name="fees", directory_size=150)
    (project,) = (await api.get("/api/projects")).json()
    path = f"/api/projects/{project['id']}"
    for text in ("Fees are rounded up.", "Fees are in euros.", "Gates close at ten."):
        entry = {"kind": "convention", "text": text, "line": f"{text} {'x' * 40}"}
        answer = await api.post(f"{path}/points", json=entry)
        assert answer.status_code == 201, answer.text
    cast = make_cast([])
    cast.plays = {TASK: sorts, "How are fees rounded?": reads}
    marks: list[Marks] = []
    async with run_worker(cast, tmp_path, asked_for=marks):
        async with asyncio.timeout(30):
            while (shown := await _directory(api, path))["being_written"]:
                await asyncio.sleep(0.05)
        await line.enter("How are fees rounded?", "reviewer")
        async with asyncio.timeout(30):
            while "reader" not in told:
                await asyncio.sleep(0.05)
    assert "Gates close at ten." in told["writer"]
    text = shown["by_subject"]["text"]
    assert text.startswith('- Fees: How they are rounded. search_memory with "fees"')
    for one in text.splitlines():
        assert one in told["reader"]
    assert "Gates close at ten." not in told["reader"]
    # The gateway counts what the writer used for the project.
    run_id = UUID(shown["by_subject"]["run_id"])
    of_writer = [one for one in marks if one.run == run_id]
    assert of_writer
    assert {one.project for one in of_writer} == {UUID(project["id"])}


async def _directory(api: httpx.AsyncClient, path: str) -> dict[str, Any]:
    return dict((await api.get(f"{path}/memory/directory")).json())
