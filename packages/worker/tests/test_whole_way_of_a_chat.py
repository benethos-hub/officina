"""A chat with files, from its first text to a thread that goes on from it."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest
from docx import Document
from PIL import Image
from pydantic_ai.messages import (
    BinaryImage,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.texts import MAX_TEXT

Runs = Callable[[int], Awaitable[list[dict[str, Any]]]]


def _sign() -> bytes:
    written = BytesIO()
    Image.new("RGB", (40, 20), "red").save(written, "PNG")
    return written.getvalue()


def _letter() -> bytes:
    letter, written = Document(), BytesIO()
    letter.add_paragraph("The heat pump comes in May.")
    letter.save(written)
    return written.getvalue()


def _items(messages: list[ModelMessage]) -> list[Any]:
    """Return all that a model gets of texts and pictures, in the order of the talk."""
    found: list[Any] = []
    for message in messages:
        for part in message.parts if isinstance(message, ModelRequest) else ():
            if isinstance(part, ToolReturnPart):
                found += part.content_items()
            elif isinstance(part, UserPromptPart):
                content = part.content
                found += [content] if isinstance(content, str) else content
    return found


class Models:
    """Stands in for the models of the chat and of the thread.

    ``asks`` holds the call that an agent makes before it answers a text.
    """

    def __init__(self) -> None:
        self.asks: dict[str, ToolCallPart] = {}
        self.got: list[list[Any]] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if [tool.name for tool in info.output_tools] == ["end_fold"]:
            fold = {"summary": "They asked for the red sign in sign.png."}
            return ModelResponse([ToolCallPart("end_fold", fold, "fold")])
        items = _items(messages)
        returned = isinstance(messages[-1].parts[-1], ToolReturnPart)
        if not returned:
            # The record of a thread holds earlier texts. The newest one counts.
            for text, call in reversed(self.asks.items()):
                if any(isinstance(one, str) and text in one for one in items[-4:]):
                    return ModelResponse([call])
        self.got.append(items)
        return ModelResponse(
            [TextPart(f"answer {len(self.got)} ".ljust(MAX_TEXT, "."))]
        )


def _pictures(items: list[Any]) -> int:
    return sum(isinstance(one, BinaryImage) for one in items)


def _has(items: list[Any], words: str) -> bool:
    return any(isinstance(one, str) and words in one for one in items)


@pytest.fixture
def seeing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("benethos_officina_worker.turns.turn.sees", lambda model: True)


@pytest.mark.usefixtures("seeing")
async def test_a_chat_with_files_goes_on_in_a_project(
    api: httpx.AsyncClient, run_worker: Any, opened_here: Any, tmp_path: Path
) -> None:
    models = Models()
    copies = tmp_path / "copies"
    copies.mkdir()

    async def send(name: str, content: bytes) -> str:
        answer = await api.post(f"/api/files/{name}", content=content)
        assert answer.status_code == 201, answer.text
        return str(answer.json()["id"])

    async def finished(path: str, count: int) -> list[dict[str, Any]]:
        """Wait until so many runs have finished, and return them."""
        async with asyncio.timeout(120):
            while True:
                answer = (await api.get(path)).json()
                runs: list[dict[str, Any]] = (
                    answer if isinstance(answer, list) else answer["runs"]
                )
                states = [one["state"] for one in runs]
                assert "failed" not in states, runs
                if states.count("finished") == count:
                    return runs
                await asyncio.sleep(0.02)

    async with run_worker(models, tmp_path, copies, opened_here):
        models.asks["What do they say?"] = ToolCallPart(
            "read_project_file", {"name": "letter.docx"}
        )
        files = [await send("sign.png", _sign()), await send("letter.docx", _letter())]
        body = {"text": "What do they say?", "attachments": files}
        chat = f"/api/chats/{(await api.post('/api/chats', json=body)).json()['id']}"
        await finished(chat, 1)
        # The picture came by itself, and the document when the agent opened it.
        assert _pictures(models.got[0]) == 1
        assert _has(models.got[0], "The heat pump comes in May.")

        for count, text in ((2, "b" * MAX_TEXT), (3, "c" * MAX_TEXT)):
            await api.post(f"{chat}/runs", json={"text": text})
            if count == 2:
                await finished(chat, 2)
        fold = (await finished(chat, 4))[-1]
        assert fold["folds_to"] is not None
        # An earlier text brings no picture along. Its file has a name.
        assert _pictures(models.got[1]) == 0
        assert _has(models.got[1], "- sign.png (image/png,")

        models.asks["Which colour?"] = ToolCallPart(
            "read_project_file", {"name": "sign.png"}
        )
        await api.post(f"{chat}/runs", json={"text": "Which colour?"})
        await finished(chat, 5)
        assert _has(models.got[3], "They asked for the red sign in sign.png.")
        assert _pictures(models.got[3]) == 1

        new = {"new_project": {"name": "house", "makes_repository": False}}
        thread = (await api.post(f"{chat}/move", json=new)).json()
        given = f"/api/projects/{thread['project_id']}/attachments"
        page = (await api.get(given, params={"order": "name"})).json()
        assert [one["name"] for one in page["files"]] == ["letter.docx", "sign.png"]

        models.asks["Go on."] = ToolCallPart("read_run", {"run": 1})
        path = f"/api/threads/{thread['id']}/runs"
        entered = await api.post(path, json={"task": "Go on.", "type": "dispatcher"})
        assert entered.status_code == 201, entered.text
        await finished(path, 6)
    # The end of the run is a notice for the coordinator. It can begin before this.
    (asked,) = [one for one in models.got if _has(one, "Go on.")]
    assert _has(asked, "They asked for the red sign in sign.png.")
    assert _has(asked, "What do they say?")
    assert _has(asked, "- letter.docx (")
