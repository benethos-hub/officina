"""Every agent is told the same about the system, and nobody else is shown it."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import get_args

import httpx
import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.descriptions.agent_types import Tool
from benethos_officina_server.domain.catalog import read_catalog

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
CONFIG = Path(__file__).resolve().parents[3] / "config"
# Those that no file of a type names.
FROM_THE_SYSTEM = {"ask_above", "spawn_agent"}


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return CONFIG


def _text() -> str:
    text = read_catalog(CONFIG).system
    assert text is not None
    return text


def test_the_text_of_the_repository_names_only_tools_that_exist() -> None:
    named = set(re.findall(r"`(\w+)`", _text()))
    assert named <= FROM_THE_SYSTEM | set(get_args(Tool))


async def test_every_agent_gets_it_first_and_no_answer_holds_it(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    told: dict[str, str] = {}

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        coordinates = any(one.name == "open_thread" for one in info.function_tools)
        told["coordinator" if coordinates else "reader"] = str(info.instructions)
        return ModelResponse([TextPart("Done.")])

    fields = {"name": "parking", "notices": False}
    project = (await api.post("/api/projects", json=fields)).json()["id"]
    threads = (await api.get(f"/api/projects/{project}/threads")).json()
    (console,) = [one["id"] for one in threads if one["short"] == "console"]
    url = f"/api/threads/{console}/runs"
    first = (await api.post(url, json={"task": "Look."})).json()["id"]
    second = await begin_on(tmp_path, "Look.", "reader")
    runs = [f"/api/runs/{one}" for one in (first, second)]
    async with run_worker(answer, tmp_path), asyncio.timeout(20):
        for run in runs:
            while (await api.get(run)).json()["state"] != "finished":
                await asyncio.sleep(0.02)

    types = read_catalog(CONFIG)
    for name in ("coordinator", "reader"):
        kind = types.type(name)
        assert kind is not None
        assert told[name].startswith(f"{_text()}\n\n{kind.instructions}")
    for path in (f"{run}{more}" for run in runs for more in ("", "/agents", "/events")):
        answered = await api.get(path)
        assert answered.status_code == 200
        assert _text()[:60] not in answered.text
