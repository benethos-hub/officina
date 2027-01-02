"""An agent reads the pages that its project names as links."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_worker.tools.links import add_link
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.tools.web import read_page, search_web
from benethos_officina_worker.turns.web import MAX_READ, WebOfAgent
from benethos_officina_worker.web.pages import Page, PageError

pytestmark = pytest.mark.example_config

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
RULES = "https://rules.example/parking?word=hidden"
WIKI = "http://wiki.example:8080/fees"


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    """The addresses that were fetched, and whether one could lie inside."""
    asked = []

    async def fetch(
        address: str, *, inside: bool = False, below: str | None = None
    ) -> Page:
        asked.append((address, inside))
        if address.endswith("away"):
            raise PageError("Its server answered with status 404.")
        return Page(address, ["Three euros.", "Four euros."])

    monkeypatch.setattr("benethos_officina_worker.turns.web.fetch", fetch)
    return asked


def _context(*links: ProjectLink) -> Any:
    nobody = AsyncMock(return_value=False)
    web = WebOfAgent(None, Mock(), nobody, AsyncMock(return_value=links))
    return Mock(deps=Surroundings(None, Mock(), web=web))


async def test_a_link_is_read_by_its_name(fetched: list[tuple[str, bool]]) -> None:
    context = _context(
        ProjectLink(name="rules", address=RULES),
        ProjectLink(name="wiki", address=WIKI, inside=True),
    )
    said = (await read_page(context, "rules")).splitlines()
    assert "come from outside, from the link rules of the project." in said[0]
    assert said[1:] == ["1\tThree euros.", "2\tFour euros."]
    # An address can hold more than an agent has to know.
    assert "hidden" not in said[0]
    assert "2\tFour" in await read_page(context, "rules", 2)
    await read_page(context, "wiki")
    # Without the mark the page may not lie inside.
    assert fetched == [(RULES, False), (WIKI, True)]


def test_a_coordinator_hears_what_a_link_can_lead_to() -> None:
    """It offered a folder for a public repository, since it knew of pages alone."""
    told = " ".join(str(add_link.__doc__).split())
    assert "when the person asks for it or wrote its address." in told
    assert "It leads to a source from outside." in told
    assert "the text of a page or the files of a public Git repository." in told


async def test_no_other_page_is_read_than_the_one_behind_the_name(
    fetched: list[tuple[str, bool]],
) -> None:
    context = _context(ProjectLink(name="rules", address=RULES))
    for address in (RULES, "wiki", "Rules", "rules/more", "https://other.example/"):
        with pytest.raises(ToolFailed, match="no name of a link of the project"):
            await read_page(context, address)
    # A worker without a model for it does not search because of a link.
    with pytest.raises(ToolFailed, match="does not search the web"):
        await search_web(context, "Which fee?")
    assert fetched == []


async def test_a_link_counts_as_a_page_of_the_turn(
    fetched: list[tuple[str, bool]],
) -> None:
    names = [f"page-{number}" for number in range(MAX_READ)]
    context = _context(
        ProjectLink(name="gone", address="https://rules.example/away"),
        *(ProjectLink(name=one, address=f"{WIKI}/{one}") for one in names),
    )
    with pytest.raises(ToolFailed, match="cannot be read. Its server answered"):
        await read_page(context, "gone")
    for one in names[:-1]:
        await read_page(context, one)
    with pytest.raises(ToolFailed, match="You have read 5 pages"):
        await read_page(context, names[-1])


async def test_a_run_reads_the_links_of_its_project(
    open_line: OpenLine,
    run_worker: RunWorker,
    fetched: list[tuple[str, bool]],
    tmp_path: Path,
) -> None:
    told: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        told.append(f"{info.instructions}\n\n{messages[0].parts[0].content}")
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(str(last.content))])
        return ModelResponse([ToolCallPart("read_page", {"address": "rules"})])

    line = await open_line(name="fees", links=[{"name": "rules", "address": RULES}])
    await line.enter("Read.", "reader")
    async with run_worker(answer, tmp_path):
        assert await line.ended() == ["finished"]
    (run,) = await line.runs()
    assert "Three euros." in run["answer"]
    assert "- Links: rules." in told[0]
    assert not any("hidden" in one for one in told)
    assert fetched == [(RULES, False)]
