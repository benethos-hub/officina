"""An agent brings the start of a project into its copy and says how it ended."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.messaging.events import AgentFinished, Event
from benethos_officina_common.messaging.outcomes import Checked, Joined
from benethos_officina_common.messaging.turns import (
    Briefing,
    Remote,
    Source,
    Step,
    StepStored,
    Workplace,
)
from benethos_officina_server.domain.catalog import read_catalog
from benethos_officina_worker.agent import build_agent
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given, usual

CONFIG = Path(__file__).resolve().parents[3] / "config"
MERGE = "git merge --no-edit officina/start"
JOINED = {"answer": "Both are in.", "start_is_in": True, "tests": "passed"}


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _source(repository: Path, **fields: Any) -> Source:
    known: dict[str, Any] = {
        "repository": repository.name,
        "branch": None,
        "commit": _git(repository, "rev-parse", "HEAD"),
        "thread_branch": None,
        "remote": None,
    }
    return given(Source, **known | fields)


def _copy(repository: Path, folder: Path, source: Source) -> Path:
    folder.mkdir(exist_ok=True)
    copies = Copies(Repositories(repository.parent), folder)
    place = given(Workplace, owner=uuid4(), origin=None)
    return copies.made_from(source).open(uuid4(), place, new=True).working_copy


@pytest.mark.parametrize("named", [True, False])
def test_a_copy_names_the_newest_start(
    trial_repository: Path, tmp_path: Path, commit_file: Any, *, named: bool
) -> None:
    start = _git(trial_repository, "branch", "--show-current")
    # The work of the thread began before the start moved.
    source = _source(trial_repository, start_branch=start if named else None)
    newest = commit_file(trial_repository, "new.txt", "new")
    folder = _copy(trial_repository, tmp_path / "copies", source)
    assert _git(folder, "rev-parse", "HEAD") == source.commit
    assert _git(folder, "rev-parse", "officina/start") == newest
    subprocess.run(MERGE.split(), cwd=folder, check=True, capture_output=True)
    assert (folder / "new.txt").read_text() == "new"


def test_a_copy_can_be_without_the_start(
    trial_repository: Path, tmp_path: Path
) -> None:
    gone = _source(trial_repository, start_branch="gone")
    remote = Remote(address="https://git.example/team/parking", branch=None)
    with_remote = _source(trial_repository, remote=remote)
    for source in (gone, with_remote):
        folder = _copy(trial_repository, tmp_path / "copies", source)
        assert _git(folder, "for-each-ref", "refs/remotes/officina") == ""


class Server:
    """Keeps the steps and events of one agent."""

    def __init__(self, *answers: ModelResponse) -> None:
        self.steps: list[Step] = []
        self.events: list[Event] = []
        self.seen: list[AgentInfo] = []
        self.loses_the_end = False
        self._answers = answers

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.seen.append(info)
        return self._answers[sum(isinstance(m, ModelResponse) for m in messages)]

    async def _store(
        self, step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        self.steps.append(step)
        return given(StepStored, messages=())

    async def _report(self, event: Event) -> None:
        if self.loses_the_end and isinstance(event, AgentFinished):
            raise ServerConnectionError("gone")
        self.events.append(event)

    async def turn(self, folder: Path, ends: str | None, number: int = 1) -> None:
        catalog = read_catalog(CONFIG)
        kind = catalog.type("integrator" if ends == "joining" else "reader")
        briefing = Briefing.model_validate(
            usual(Briefing)
            | {
                "turn": number,
                "went_on": "worker_lost" if number > 1 else None,
                "type": kind and kind.model_copy(update={"workplace": "none"}),
                "task": "Bring it together.",
                "project_id": None,
                "instructions": None,
                "record": None,
                "thread_branch": None,
                "lacks_repository": False,
                "last_step": len(self.steps),
                "last_seq": len(self.events),
                "confirm_within": 30,
                "max_requests": 9,
                "spawns": (),
                "workflows": (),
                "workflow": None,
                "check": None,
                "results": None,
                "console": None,
                "ends": ends,
                "messages": (),
            }
        )
        no_tree: Any = None
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(list(self.steps), self._store),
            PlaceOfAgent(
                reading_of(folder),
                uuid4(),
                Tree(no_tree, uuid4(), number),
            ),
            Reporter(uuid4(), uuid4(), number, len(self.events), self._report),
        )


def _calls(name: str, given: dict[str, Any]) -> ModelResponse:
    return ModelResponse([ToolCallPart(name, given, tool_call_id=str(uuid4()))])


@pytest.mark.parametrize(
    ("ends", "given", "result", "outcome"),
    [
        ("joining", JOINED, "Both are in.", Joined(start_is_in=True, tests="passed")),
        (
            "check",
            {"verdict": "unsure", "reason": "I could not run it."},
            "I could not run it.",
            Checked(verdict="unsure"),
        ),
    ],
)
async def test_an_end_reaches_the_server_with_the_answer(
    ends: str, given: dict[str, Any], result: str, outcome: Any, tmp_path: Path
) -> None:
    server = Server(_calls(f"end_{ends}", given))
    await server.turn(tmp_path, ends)
    last = server.events[-1]
    assert isinstance(last, AgentFinished)
    assert (last.data.result.text, last.data.outcome) == (result, outcome)
    (info,) = server.seen
    # The agent cannot end with words alone, and nobody is there to be asked.
    assert not info.allow_text_output
    assert "ask_above" not in {one.name for one in info.function_tools}
    assert f"End your run with end_{ends}." in str(info.instructions)


async def test_an_end_without_words_or_with_an_unknown_one_is_asked_anew(
    tmp_path: Path,
) -> None:
    server = Server(
        ModelResponse([TextPart("Done.")]),
        _calls("end_joining", JOINED | {"answer": " "}),
        _calls("end_joining", JOINED | {"tests": "fine"}),
        _calls("end_joining", JOINED),
    )
    await server.turn(tmp_path, "joining")
    last = server.events[-1]
    assert isinstance(last, AgentFinished)
    assert last.data.outcome == Joined(start_is_in=True, tests="passed")
    told = [one for one in server.steps if b"The answer is empty." in one.message]
    assert told


async def test_the_end_is_not_lost_with_a_worker(tmp_path: Path) -> None:
    server = Server(_calls("end_joining", JOINED))
    server.loses_the_end = True
    with pytest.raises(ServerConnectionError):
        await server.turn(tmp_path, "joining")
    server.loses_the_end = False
    await server.turn(tmp_path, "joining", number=2)
    last = server.events[-1]
    assert isinstance(last, AgentFinished)
    assert last.data.outcome == Joined(start_is_in=True, tests="passed")
    assert len(server.seen) == 1


async def test_another_agent_ends_as_before(tmp_path: Path) -> None:
    server = Server(ModelResponse([TextPart("So.")]))
    await server.turn(tmp_path, None)
    last = server.events[-1]
    assert isinstance(last, AgentFinished)
    assert (last.data.result.text, last.data.outcome) == ("So.", None)
