"""One run goes from the API through NATS to a worker and back."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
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

from agent_xt_agents.command import main

PREFIX = "AGENT_XT_WORKER_"
RunWorker = Callable[..., AbstractAsyncContextManager[None]]


def _reads_and_answers(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    last = messages[-1].parts[-1]
    if isinstance(last, ToolReturnPart):
        return ModelResponse([TextPart(f"It says: {last.content}")])
    return ModelResponse([ToolCallPart("read_file", {"path": "notes.txt"})])


def _raises(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    raise RuntimeError("private words")


async def _start(api: httpx.AsyncClient, task: str) -> str:
    answer = await api.post("/api/runs", json={"task": task})
    return str(answer.json()["id"])


async def _ended(api: httpx.AsyncClient, run_id: str) -> str:
    async with asyncio.timeout(5):
        while True:
            state = (await api.get(f"/api/runs/{run_id}")).json()["state"]
            if state in ("finished", "failed"):
                return str(state)
            await asyncio.sleep(0.02)


async def test_a_run_arrives_at_the_api_with_all_its_events(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    run_id = await _start(api, "Read notes.txt.")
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
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    run_id = await _start(api, "Read notes.txt.")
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
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    failing = await _start(api, "private words")
    async with run_worker(_raises, tmp_path):
        assert await _ended(api, failing) == "failed"
        assert await _ended(api, await _start(api, "another task")) == "failed"
    events = (await api.get(f"/api/runs/{failing}/events")).json()
    assert events[-1]["data"]["error"] == "RuntimeError"


def _refused(capsys: pytest.CaptureFixture[str]) -> str:
    """Run the command, expect an error code and return its one sentence."""
    assert main(["work", "--workdir", "."]) != 0
    text = capsys.readouterr().err
    sentences = [line for line in text.splitlines() if not line.startswith("WARNING")]
    assert len(sentences) == 1
    return sentences[0]


@pytest.mark.parametrize(
    ("name", "value", "sentence"),
    [
        ("NATS_USER", None, "The variable AGENT_XT_WORKER_NATS_USER is not set."),
        ("MODELS", None, "The variable AGENT_XT_WORKER_MODELS is not set."),
        ("MODELS", "{", "The variable AGENT_XT_WORKER_MODELS is not valid."),
        ("MODELS", '{"a": {}}', "The variable AGENT_XT_WORKER_MODELS is not valid."),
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
        main(["work", "--workdir", "no-such-folder"])
    assert end.value.code == 2
    assert "there is no folder" in capsys.readouterr().err


def test_the_copies_do_not_lie_in_the_folder_that_they_are_made_from(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "inner").mkdir()
    for workdir, copies in ((tmp_path, tmp_path / "inner"), (tmp_path, tmp_path)):
        for pair in ((workdir, copies), (copies, workdir)):
            with pytest.raises(SystemExit):
                main(["work", "--workdir", str(pair[0]), "--copies", str(pair[1])])
            assert "must not lie in one another" in capsys.readouterr().err


def test_the_command_turns_off_the_check_for_updates(
    variables: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(f"{PREFIX}MODELS")
    monkeypatch.setenv("PYDANTIC_AI_NO_BANNER", "set before")
    assert main(["work", "--workdir", "."]) == 2
    assert os.environ.get("PYDANTIC_AI_NO_VERSION_CHECK") == "1"
    assert os.environ["PYDANTIC_AI_NO_BANNER"] == "set before"
