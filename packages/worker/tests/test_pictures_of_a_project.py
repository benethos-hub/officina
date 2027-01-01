"""An agent sees a picture, and it sees it again in a later turn.

The picture is a file of the project, or it lies in the workplace of the agent.
"""

from __future__ import annotations

from base64 import b64encode
from collections.abc import Callable
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic_ai import Agent, FunctionToolset
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    BinaryImage,
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.events import Event, ToolReturned
from benethos_officina_common.messaging.files import FileOfTask
from benethos_officina_common.messaging.turns import (
    Briefing,
    Step,
    StepStored,
    Workplace,
)
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.reading.program import pictures
from benethos_officina_worker.reading.reader import MOST_PICTURES, Reader
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.striking import Struck
from benethos_officina_worker.tools.surroundings import FileContent, Surroundings
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent, WorkplaceOfAgent
from given_messages import given

LOOKS = given(
    AgentType,
    name="looks",
    description="Looks at pictures.",
    model="small",
    tools=("read_project_file", "read_file"),
    spawns=(),
    instructions="Look.",
)
ABOUT = (
    "[sign.png, version 1, is a picture of 3000 x 300 pixels. You get it with"
    " 2576 x 258 pixels. When small print matters, an agent with a workplace can cut"
    " out a part and look at that.]"
)
RUN = uuid4()
# The calls for a file of the project and for one in the workplace.
SIGN = ToolCallPart("read_project_file", {"name": "sign.png"})
CHART = ToolCallPart("read_file", {"path": "../temp/chart.png"})


def _sign(colour: str) -> bytes:
    written = BytesIO()
    Image.new("RGB", (3_000, 300), colour).save(written, "PNG")
    return written.getvalue()


class Project:
    """A project with files, and one agent whose turns go to one worker after another.

    The model of the test makes the calls in ``asks``, one list with each of its
    answers. Then it is done. ``got`` is what it has got when it was asked last.
    """

    def __init__(self, opened_here: Any, folder: Path) -> None:
        self.files: dict[str, bytes] = {"sign.png": _sign("red")}
        self.copies = Copies(Repositories(), folder)
        self.workplace = given(Workplace, owner=uuid4(), has_copy=False, origin=None)
        temp = self.copies.open(RUN, self.workplace, new=True).temp
        self.chart = temp / "chart.png"
        self.asks = [[SIGN]]
        self.got: list[Any] = []
        self.begins_with: list[Any] = []
        self.steps: list[Step] = []
        self.events: list[Event] = []
        self.containers = opened_here
        self.sees = True
        # What came with the task.
        self.given: tuple[FileOfTask, ...] = ()
        self.kind = LOOKS

    async def read(self, name: str, version: int | None) -> FileContent:
        if name not in self.files:
            raise ToolFailed(f"The project has no file {name}.")
        return FileContent(name, version or 1, self.files[name])

    def _answer(self, messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        self.got = [
            item
            for message in messages
            for part in message.parts
            if isinstance(part, ToolReturnPart)
            for item in part.content_items()
        ]
        first = messages[0].parts[0]
        assert isinstance(first, UserPromptPart)
        self.begins_with = (
            [first.content] if isinstance(first.content, str) else list(first.content)
        )
        number = sum(isinstance(one, ModelResponse) for one in messages)
        if number == len(self.asks):
            return ModelResponse([TextPart("done")])
        # Each call has an id of its own.
        return ModelResponse(
            [replace(one, tool_call_id=uuid4().hex) for one in self.asks[number]]
        )

    async def turn(self, *, lost_before: int | None = None) -> list[Any]:
        """Return what the model got. The worker can be lost before a step is stored."""

        async def store(
            step: Step, takes: Messages, meets: UUID | None = None
        ) -> StepStored:
            if step.number == lost_before:
                raise ServerConnectionError("gone")
            self.steps.append(step)
            return given(StepStored, messages=())

        async def report(event: Event) -> None:
            self.events.append(event)

        agent_id, number = uuid4(), 1 if not self.steps else 2
        briefing = given(
            Briefing,
            turn=number,
            went_on="worker_lost" if number > 1 else None,
            type=self.kind,
            task="Look at the sign.",
            files=self.given,
            project_id=uuid4(),
            instructions=None,
            record=None,
            thread_branch=None,
            lacks_repository=True,
            last_step=len(self.steps),
            last_seq=len(self.events),
            confirm_within=30,
            max_requests=50,
            spawns=(),
            workflows=(),
            workflow=None,
            check=None,
            results=None,
            console=None,
            messages=(),
        )
        no_server: Any = None
        files: Any = self
        reader = None if self.containers is None else Reader(self.containers)
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(list(self.steps), store),
            PlaceOfAgent(
                self.copies,
                RUN,
                Tree(no_server, agent_id, number),
                workplace=WorkplaceOfAgent(self.workplace, own=True, new=False),
                files=files,
                reader=reader,
            ),
            Reporter(uuid4(), agent_id, number, len(self.events), report),
        )
        return self.got


@pytest.fixture
def project(
    opened_here: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Project:
    project = Project(opened_here, tmp_path)
    monkeypatch.setattr(
        "benethos_officina_worker.turns.turn.sees", lambda model: project.sees
    )
    return project


async def _lost(project: Project) -> list[Any]:
    """Lose the worker after the model saw what it asked for first."""
    with pytest.raises(ServerConnectionError):
        await project.turn(lost_before=4)
    assert len(project.steps) == 3
    return project.got


async def test_no_step_and_no_event_holds_a_picture(project: Project) -> None:
    about, picture = await project.turn()
    assert about == ABOUT
    with Image.open(BytesIO(picture.data)) as shown:
        assert (shown.size, shown.getpixel((9, 9))) == ((2_576, 258), (255, 0, 0))
    stored = b"".join(step.message for step in project.steps)
    assert b"sign.png" in stored
    assert b64encode(picture.data)[:40] not in stored
    assert len(stored) < 5_000
    (returned,) = [one for one in project.events if isinstance(one, ToolReturned)]
    assert returned.data.result.text == ABOUT


async def test_an_agent_sees_its_pictures_again_in_a_later_turn(
    project: Project, caplog: pytest.LogCaptureFixture
) -> None:
    before = await _lost(project)
    assert await project.turn() == before
    assert isinstance(before[1], BinaryImage)
    assert not caplog.records
    # The step after the picture is the next one. Nothing was stored twice.
    assert [step.number for step in project.steps] == [1, 2, 3, 4]


def _removed(project: Project) -> None:
    project.files.clear()


def _replaced(project: Project) -> None:
    project.files["sign.png"] = _sign("blue")


def _not_seen(project: Project) -> None:
    project.sees = False


def _not_opened(project: Project) -> None:
    project.containers = None


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_removed, "The project has no file sign.png."),
        (_replaced, "Another file has the name sign.png now."),
        (_not_seen, "Your model takes no pictures now."),
        (
            _not_opened,
            "sign.png is no text in UTF-8, and this worker cannot open other files.",
        ),
    ],
)
async def test_a_sentence_stands_in_the_place_of_a_picture_that_is_gone(
    change: Callable[[Project], None], reason: str, project: Project
) -> None:
    await _lost(project)
    change(project)
    assert await project.turn() == [ABOUT, f"[A picture stood here. {reason}]"]


async def test_an_agent_sees_a_picture_of_its_workplace_again(project: Project) -> None:
    project.chart.write_bytes(_sign("red"))
    project.asks = [[CHART]]
    before = await _lost(project)
    about, picture = before
    assert about == ABOUT.replace("sign.png, version 1,", "../temp/chart.png")
    assert isinstance(picture, BinaryImage)
    assert await project.turn() == before
    stored = b"".join(step.message for step in project.steps)
    assert b64encode(picture.data)[:40] not in stored


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (None, "There is no file ../temp/chart.png."),
        (_sign("blue"), "Another file has the name ../temp/chart.png now."),
        (b"a text", "Another file has the name ../temp/chart.png now."),
    ],
)
async def test_a_picture_that_a_command_changed_is_not_shown_again(
    content: bytes | None, reason: str, project: Project
) -> None:
    project.chart.write_bytes(_sign("red"))
    # Both kinds stand side by side in one answer.
    project.asks = [[CHART, SIGN]]
    before = await _lost(project)
    if content is None:
        project.chart.unlink()
    else:
        project.chart.write_bytes(content)
    said = f"[A picture stood here. {reason}]"
    assert await project.turn() == [before[0], said, *before[2:]]


async def test_another_sandbox_image_can_make_another_picture(
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _lost(project)
    monkeypatch.setattr(pictures, "LONGEST_SIDE", 1_000)
    _, picture = await project.turn()
    with Image.open(BytesIO(picture.data)) as shown:
        assert shown.size == (1_000, 100)
    assert "A picture is not the same" in caplog.text
    assert "sign.png" not in caplog.text


async def test_a_credential_is_struck_from_the_text_on_a_picture() -> None:
    picture = BinaryImage(b"hidden", media_type="image/png")

    async def look() -> list[str | BinaryImage]:
        return ["The hidden sign.", picture]

    def strike(text: str) -> str:
        return text.replace("hidden", "***")

    got: list[Any] = []

    def answer(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        got.append(messages[-1].parts[0])
        call = ToolCallPart("look", {})
        return ModelResponse([call if len(messages) == 1 else TextPart("done")])

    tools = FunctionToolset[Surroundings]([look])
    agent = Agent(
        FunctionModel(answer), deps_type=Surroundings, toolsets=[Struck(tools)]
    )
    no_tree: Any = None
    await agent.run("Look.", deps=Surroundings(None, no_tree, strike=strike))
    assert got[1].content == ["The *** sign.", picture]


async def test_an_agent_gets_a_limited_number_of_pictures(project: Project) -> None:
    project.chart.write_bytes(_sign("red"))
    project.asks = [[SIGN] * MOST_PICTURES + [CHART], [SIGN]]
    # The calls of one answer are made at the same time.
    got = await _lost(project)
    assert sum(isinstance(one, BinaryImage) for one in got) == MOST_PICTURES
    refused = "You have got 20 pictures, and an agent gets no more. Say in your answer"
    assert sum(refused in str(one) for one in got) == 1
    # A later turn counts those of the earlier one.
    got = await project.turn()
    assert sum(isinstance(one, BinaryImage) for one in got) == MOST_PICTURES
    assert sum(refused in str(one) for one in got) == 2


SENT = FileOfTask(name="sign.png", version=1)


async def test_a_picture_of_the_task_stands_behind_it(project: Project) -> None:
    project.given = (SENT, FileOfTask(name="fees.csv", version=1))
    project.asks = [[CHART]]
    project.chart.write_bytes(_sign("blue"))
    with pytest.raises(ServerConnectionError):
        await project.turn(lost_before=4)
    text, about, picture = project.begins_with
    assert (text, about) == ("Look at the sign.", ABOUT)
    assert isinstance(picture, BinaryImage)
    stored = b"".join(step.message for step in project.steps)
    assert b"sign.png" in stored
    assert b64encode(picture.data)[:40] not in stored
    # Another worker makes it ready again from what the step names.
    project.given = ()
    await project.turn()
    assert project.begins_with == [text, about, picture]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_removed, "The project has no file sign.png."),
        (_not_seen, "sign.png is a picture, and your model takes none."),
        (_not_opened, "this worker cannot open other files."),
    ],
)
async def test_a_picture_of_the_task_that_cannot_be_shown_is_named(
    change: Callable[[Project], None], reason: str, project: Project
) -> None:
    project.given, project.asks = (SENT,), []
    change(project)
    await project.turn()
    text, said = project.begins_with
    assert text == "Look at the sign."
    assert reason in said


async def test_an_agent_that_reads_no_file_gets_the_name_alone(
    project: Project,
) -> None:
    project.given, project.asks = (SENT,), []
    project.kind = LOOKS.model_copy(update={"tools": ("read_file",)})
    await project.turn()
    assert project.begins_with == ["Look at the sign."]
