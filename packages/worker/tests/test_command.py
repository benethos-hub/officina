"""One run goes from the API through NATS to a worker and back."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.command import main

PREFIX = "OFFICINA_WORKER_"
BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[None]]


def _reads_and_answers(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    last = messages[-1].parts[-1]
    if isinstance(last, ToolReturnPart):
        return ModelResponse([TextPart(f"It says: {last.content}")])
    return ModelResponse([ToolCallPart("read_file", {"path": "notes.txt"})])


def _raises(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    raise RuntimeError("private words")


async def _ended(api: httpx.AsyncClient, run_id: str) -> str:
    # Only ends a test that hangs.
    async with asyncio.timeout(30):
        while True:
            state = (await api.get(f"/api/runs/{run_id}")).json()["state"]
            if state in ("finished", "failed"):
                return str(state)
            await asyncio.sleep(0.02)


async def test_a_run_arrives_at_the_api_with_all_its_events(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    run_id = await begin_on(tmp_path, "Read notes.txt.")
    async with run_worker(_reads_and_answers, tmp_path):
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
    assert events[-1]["data"]["result"]["text"] == "It says: 1\tthree words here"
    (run,) = (await api.get("/api/runs")).json()
    assert (run["id"], run["task"]) == (run_id, "Read notes.txt.")


async def test_the_tokens_of_the_server_and_of_the_worker_agree(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    run_id = await begin_on(tmp_path, "Read notes.txt.")
    async with run_worker(_reads_and_answers, tmp_path):
        await _ended(api, run_id)
    events = (await api.get(f"/api/runs/{run_id}/events")).json()
    # The server adds up the events, the worker the stored steps.
    summed = [
        sum(one["data"][name] for one in events if one["kind"] == "model_responded")
        for name in ("input_tokens", "output_tokens")
    ]
    (agent,) = (await api.get(f"/api/runs/{run_id}/agents")).json()
    totals = events[-1]["data"]
    assert min(summed) > 0
    assert summed == [totals["input_tokens"], totals["output_tokens"]]
    assert summed == [agent["input_tokens"], agent["output_tokens"]]


async def test_one_worker_works_on_one_run_after_another(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    failing = await begin_on(tmp_path, "private words")
    async with run_worker(_raises, tmp_path):
        assert await _ended(api, failing) == "failed"
        assert await _ended(api, await begin_on(tmp_path, "another task")) == "failed"
    events = (await api.get(f"/api/runs/{failing}/events")).json()
    assert events[-1]["data"]["error"] == "RuntimeError"


def _refused(capsys: pytest.CaptureFixture[str]) -> str:
    """Run the command, expect an error code and return its one sentence."""
    assert main(["work"]) != 0
    text = capsys.readouterr().err
    sentences = [line for line in text.splitlines() if not line.startswith("WARNING")]
    assert len(sentences) == 1
    return sentences[0]


@pytest.mark.parametrize(
    ("name", "value", "sentence"),
    [
        ("NATS_USER", None, "The variable OFFICINA_WORKER_NATS_USER is not set."),
        ("MODELS", None, "The variable OFFICINA_WORKER_MODELS is not set."),
        ("MODELS", "{", "The variable OFFICINA_WORKER_MODELS is not valid."),
        ("MODELS", '{"a": {}}', "The variable OFFICINA_WORKER_MODELS is not valid."),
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
    assert _refused(capsys) == sentence


def test_a_folder_that_is_not_there_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as end:
        main(["work", "--repositories", "no-such-folder"])
    assert end.value.code == 2
    assert "there is no folder" in capsys.readouterr().err


def test_the_copies_do_not_lie_in_the_folder_that_they_are_made_from(
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "inner").mkdir()
    inner, beside = str(tmp_path / "inner"), str(tmp_path_factory.mktemp("beside"))
    for one, other in ((str(tmp_path), inner), (inner, inner), (inner, str(tmp_path))):
        with pytest.raises(SystemExit):
            main(["work", "--repositories", one, "--copies", other])
        error = capsys.readouterr().err
        assert "--copies and --repositories must not lie in one another" in error
        for more in (["--copies", beside, "--repositories", one], ["--copies", one]):
            with pytest.raises(SystemExit):
                main(["work", *more, "--files", other])
            error = capsys.readouterr().err
            assert f"--files and {more[-2]} must not lie in one another" in error
            with pytest.raises(SystemExit):
                main(["work", *more, "--folders", other])
            error = capsys.readouterr().err
            assert f"--folders and {more[-2]} must not lie in one another" in error


def test_an_option_that_is_gone_is_named(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as end:
        main(["work", "--workdir", "."])
    assert end.value.code == 2
    last = capsys.readouterr().err.splitlines()[-1]
    assert last.endswith("error: unrecognized arguments: --workdir .")


def test_the_command_turns_off_the_check_for_updates(
    variables: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(f"{PREFIX}MODELS")
    monkeypatch.setenv("PYDANTIC_AI_NO_BANNER", "set before")
    assert main(["work"]) == 2
    assert os.environ.get("PYDANTIC_AI_NO_VERSION_CHECK") == "1"
    assert os.environ["PYDANTIC_AI_NO_BANNER"] == "set before"
