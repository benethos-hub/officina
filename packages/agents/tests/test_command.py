"""One run goes from the command through NATS and the server to the API."""

from __future__ import annotations

import asyncio
import json
import os
import socket
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from uuid import uuid4

import httpx
import nats
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agent_xt_agents.command import main
from agent_xt_agents.settings import Settings
from agent_xt_server.service import serve
from agent_xt_server.settings import Settings as ServerSettings
from agent_xt_server.storage.revisions import upgrade

PREFIX = "AGENT_XT_WORKER_"
TURNED_OFF = ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER")
MODELS = {"small": {"way": "gateway", "name": "small-model"}}
Answer = Callable[[list[ModelMessage], AgentInfo], ModelResponse]


@pytest.fixture
def variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the variables of a worker that reaches no server."""
    for name in list(os.environ):
        if name.startswith(PREFIX):
            monkeypatch.delenv(name)
    for name in TURNED_OFF:
        # Set first, so that the end of the test removes what the command sets.
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://127.0.0.1:1")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "worker")
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", uuid4().hex)
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps(MODELS))


@pytest.fixture
def worker_of_the_tests(
    variables: None,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Point the worker at the NATS server of the tests."""
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", nats_address)
    monkeypatch.setenv(f"{PREFIX}NATS_USER", nats_worker[0])
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", nats_worker[1])
    monkeypatch.setenv(f"{PREFIX}SUBJECT_PREFIX", subject_prefix)


@pytest.fixture
async def api(
    empty_postgres_url: str,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
) -> AsyncIterator[httpx.AsyncClient]:
    """The API of a whole server that runs in the test."""
    await asyncio.to_thread(upgrade, empty_postgres_url)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    user, password = nats_server
    settings = ServerSettings.model_validate(
        {
            "database_url": empty_postgres_url,
            "nats_address": nats_address,
            "nats_user": user,
            "nats_password": password,
            "subject_prefix": subject_prefix,
            "stream_max_bytes": 1024 * 1024,
            "port": port,
        }
    )
    stop = asyncio.Event()
    serving = asyncio.create_task(serve(settings, stop))
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
        async with asyncio.timeout(15):
            while True:
                try:
                    await client.get("/api/runs")
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.05)
        yield client
    stop.set()
    await serving
    bare = await nats.connect(
        nats_address, user=user, password=password, inbox_prefix="_INBOX_SERVER"
    )
    await bare.jetstream().delete_stream(f"EVENTS_{subject_prefix}")
    await bare.close()


def _reads_and_answers(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    last = messages[-1].parts[-1]
    if isinstance(last, ToolReturnPart):
        return ModelResponse([TextPart(f"It says: {last.content}")])
    return ModelResponse([ToolCallPart("read_file", {"path": "notes.txt"})])


def _raises(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    raise RuntimeError("private words")


async def _start(answer: Answer, directory: Path) -> int:
    """Run the command beside the server, with a stand-in for the model."""

    def build_model(name: str, settings: Settings) -> Model:
        assert name == "small"
        return FunctionModel(answer)

    arguments = ["run", "--task", "Read notes.txt."]
    arguments += ["--workdir", str(directory), "--model", "small"]
    return await asyncio.to_thread(main, arguments, build_model)


async def _ended(api: httpx.AsyncClient, run_id: str) -> str:
    async with asyncio.timeout(5):
        while True:
            state = (await api.get(f"/api/runs/{run_id}")).json()["state"]
            if state in ("finished", "failed"):
                return str(state)
            await asyncio.sleep(0.02)


async def test_a_run_arrives_at_the_api_with_all_its_events(
    api: httpx.AsyncClient,
    worker_of_the_tests: None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    assert await _start(_reads_and_answers, tmp_path) == 0
    run_id = capsys.readouterr().out.strip()
    assert await _ended(api, run_id) == "finished"

    events = (await api.get(f"/api/runs/{run_id}/events")).json()
    assert [event["kind"] for event in events] == [
        "agent_started",
        "model_requested",
        "model_responded",
        "tool_called",
        "tool_returned",
        "model_requested",
        "model_responded",
        "agent_finished",
    ]
    assert events[-1]["data"]["result"]["text"] == "It says: three words here"
    (run,) = (await api.get("/api/runs")).json()
    assert (run["id"], run["task"]) == (run_id, "Read notes.txt.")


async def test_an_agent_that_fails_gives_an_error_code(
    api: httpx.AsyncClient,
    worker_of_the_tests: None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert await _start(_raises, tmp_path) == 1
    printed = capsys.readouterr()
    assert printed.err == "The agent failed with RuntimeError.\n"
    assert await _ended(api, printed.out.strip()) == "failed"


def _refused(arguments: list[str], capsys: pytest.CaptureFixture[str]) -> str:
    """Run the command, expect an error code and return its one sentence."""
    given = {"--task": "a task", "--workdir": ".", "--model": "small"}
    line = ["run"]
    for name, value in given.items():
        line += [name, value]
    assert main(line + arguments) != 0
    text = capsys.readouterr().err
    assert len(text.splitlines()) == 1
    return text


def test_no_server_gives_one_plain_sentence(
    worker_of_the_tests: None, capsys: pytest.CaptureFixture[str]
) -> None:
    def build_model(name: str, settings: Settings) -> Model:
        return FunctionModel(_raises)

    line = ["run", "--task", "a task", "--workdir", ".", "--model", "small"]
    assert main(line, build_model) == 1
    assert capsys.readouterr().err == "No server answers the request.\n"


@pytest.mark.parametrize(
    ("name", "value", "sentence"),
    [
        ("NATS_USER", None, "The variable AGENT_XT_WORKER_NATS_USER is not set."),
        ("MODELS", None, "The variable AGENT_XT_WORKER_MODELS is not set."),
        ("MODELS", "{", "The variable AGENT_XT_WORKER_MODELS is not valid."),
        ("MODELS", '{"a": {}}', "The variable AGENT_XT_WORKER_MODELS is not valid."),
        ("MODELS", "{}", "Known names: none."),
        ("GATEWAY_KEY", None, "AGENT_XT_WORKER_GATEWAY_KEY."),
    ],
)
def test_a_setting_that_is_missing_or_wrong_is_named(
    name: str,
    value: str | None,
    sentence: str,
    variables: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    if value is None:
        monkeypatch.delenv(PREFIX + name, raising=False)
    else:
        monkeypatch.setenv(PREFIX + name, value)
    assert sentence in _refused([], capsys)


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        (["--task", " "], "the task is empty"),
        (["--task", "a" * 16_001], "longer than 16000 characters"),
        (["--workdir", "no-such-folder"], "there is no folder"),
    ],
    ids=["empty", "long", "folder"],
)
def test_an_argument_that_does_not_fit_is_refused(
    arguments: list[str], reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    line = ["run", "--task", "a task", "--workdir", ".", "--model", "small"]
    with pytest.raises(SystemExit) as end:
        main(line + arguments)
    assert end.value.code == 2
    assert reason in capsys.readouterr().err


def test_the_command_turns_off_the_check_for_updates(
    variables: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYDANTIC_AI_NO_BANNER", "set before")
    code = main(["run", "--task", "x", "--workdir", str(tmp_path), "--model", "none"])
    assert code == 2
    assert os.environ.get("PYDANTIC_AI_NO_VERSION_CHECK") == "1"
    assert os.environ["PYDANTIC_AI_NO_BANNER"] == "set before"
