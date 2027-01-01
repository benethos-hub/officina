"""An agent searches the web through the provider of a model."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.function import FunctionModel

from benethos_officina_common.messaging.event_data import MAX_PAGES, FoundPage
from benethos_officina_common.messaging.events import Event, WebSearched
from benethos_officina_worker.command import look_for_searcher
from benethos_officina_worker.models import ModelNameError, searcher_for
from benethos_officina_worker.shared.settings import Settings
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.tools.web import MAX_QUESTION, read_page, search_web
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.web import MAX_READ, MAX_SEARCHES, WebOfAgent
from benethos_officina_worker.web.pages import Page, PageError

PREFIX = "OFFICINA_WORKER_"
PAGE = "https://pages.example/one"
OTHER = "https://pages.example/two"
NOBODY = AsyncMock(return_value=False)


def _result(address: str, title: str) -> dict[str, Any]:
    return {
        "type": "web_search_result",
        "title": title,
        "url": address,
        "encrypted_content": "unreadable",
        "page_age": None,
    }


def _text(text: str, *cited: str) -> dict[str, Any]:
    citations = [
        {
            "type": "web_search_result_location",
            "url": address,
            "title": "A title",
            "cited_text": "a passage",
            "encrypted_index": "unreadable",
        }
        for address in cited
    ]
    return {"type": "text", "text": text, "citations": citations or None}


def _answer(results: Any, *texts: dict[str, Any]) -> dict[str, Any]:
    """An answer in the form of the protocol of Anthropic."""
    call = {
        "type": "server_tool_use",
        "id": "srvtoolu_1",
        "name": "web_search",
        "input": {"query": "newest release"},
    }
    returned = {
        "type": "web_search_tool_result",
        "tool_use_id": "srvtoolu_1",
        "content": results,
    }
    return {
        "id": "1",
        "type": "message",
        "role": "assistant",
        "model": "stand-in",
        "content": [call, returned, *texts],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 14_000, "output_tokens": 300},
    }


RESULTS = [_result(PAGE, "Page one"), _result(OTHER, "Page\ntwo"), _result(PAGE, "x")]


@pytest.fixture
def settings(
    provider: Any, variables: None, monkeypatch: pytest.MonkeyPatch
) -> Settings:
    """The settings of a worker that searches through the stand-in."""
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", uuid4().hex)
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", "default")
    entry = {"protocol": "anthropic", "model": "claude-haiku-5-5"}
    entry |= {"way": "gateway", "name": "small-model"}
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps({"default": entry}))
    provider.answers["/v1/messages"] = _answer(
        RESULTS, _text("The newest is 3.\n", PAGE, OTHER), _text("No more.")
    )
    return Settings()


async def _ask(
    settings: Settings, *questions: str, events: list[Event] | None = None
) -> list[ToolReturnPart]:
    """Let an agent ask each question with a call of its own."""

    def answer(messages: Any, info: Any) -> ModelResponse:
        if len(messages) > 1:
            return ModelResponse(parts=[TextPart("Done.")])
        calls = [ToolCallPart("search_web", {"question": one}) for one in questions]
        return ModelResponse(parts=calls)

    async def report(event: Event) -> None:
        if events is not None:
            events.append(event)

    searcher = searcher_for(settings)
    reporter = Reporter(uuid4(), uuid4(), 1, 0, report)
    web = None if searcher is None else WebOfAgent(searcher, reporter, NOBODY)
    agent = Agent(FunctionModel(answer), deps_type=Surroundings, tools=[search_web])
    with override_allow_model_requests(True):
        run = await agent.run("Go.", deps=Surroundings(Mock(), Mock(), web=web))
    return [
        part
        for message in run.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


async def test_an_agent_gets_the_lines_and_the_pages_marked(
    settings: Settings, provider: Any
) -> None:
    [returned] = await _ask(settings, " Which release is the newest? ")
    assert returned.outcome == "success"
    notice, marked = returned.model_response_str().split("\n\n")
    assert "come from outside" in notice
    assert marked.splitlines() == [
        "> The newest is 3. [1] [2]",
        "> No more.",
        ">",
        "> Pages:",
        f"> [1] Page one {PAGE}",
        f"> [2] Page two {OTHER}",
    ]
    [(path, _, body)] = provider.requests
    assert path.partition("?")[0] == "/v1/messages"
    assert body["model"] == "small-model"
    [tool] = body["tools"]
    assert (tool["name"], tool["max_uses"]) == ("web_search", 1)
    assert tool["allowed_callers"] == ["direct"]
    assert "Which release is the newest?" in json.dumps(body["messages"])


@pytest.mark.parametrize(
    ("question", "reason"),
    [("  ", "is empty"), ("a" * (MAX_QUESTION + 1), "more than 400 characters")],
)
async def test_a_question_that_does_not_fit_is_not_sent(
    question: str, reason: str, settings: Settings, provider: Any
) -> None:
    [returned] = await _ask(settings, question)
    assert returned.outcome == "failed"
    assert reason in returned.model_response_str()
    assert provider.requests == []


async def test_a_turn_has_a_limit_of_searches(
    settings: Settings, provider: Any
) -> None:
    returned = await _ask(settings, *["Which one?"] * (MAX_SEARCHES + 2))
    outcomes = [one.outcome for one in returned]
    assert sorted(outcomes) == ["failed"] * 2 + ["success"] * MAX_SEARCHES
    assert len(provider.requests) == MAX_SEARCHES


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (_answer([], _text("Nothing.")), "It returned no page"),
        (
            _answer(
                {"type": "web_search_tool_result_error", "error_code": "unavailable"}
            ),
            "returned no page",
        ),
        ({"type": "nonsense"}, "The search gave nothing. It failed"),
    ],
)
async def test_a_search_without_a_page_fails_with_a_reason(
    answer: dict[str, Any], reason: str, settings: Settings, provider: Any
) -> None:
    provider.answers["/v1/messages"] = answer
    events: list[Event] = []
    [returned] = await _ask(settings, "Which one?", events=events)
    assert returned.outcome == "failed"
    assert reason in returned.model_response_str()
    # The question has left the system all the same.
    [event] = events
    assert isinstance(event, WebSearched)
    assert (event.data.question.text, event.data.pages) == ("Which one?", ())


async def test_a_search_is_reported_with_what_left_the_system(
    settings: Settings,
) -> None:
    events: list[Event] = []
    await _ask(settings, "Which release is the newest?", events=events)
    [event] = events
    assert isinstance(event, WebSearched)
    assert event.data.question.text == "Which release is the newest?"
    assert event.data.queries == ("newest release",)
    assert event.data.pages == (
        FoundPage(title="Page one", address=PAGE),
        FoundPage(title="Page\ntwo", address=OTHER),
    )
    assert (event.data.input_tokens, event.data.output_tokens) == (14_000, 300)


async def test_a_page_that_no_event_can_carry_is_left_out(
    settings: Settings, provider: Any
) -> None:
    refused = [
        "javascript:alert(1)",
        "https://pages.example/a b",
        f"{PAGE}/{'a' * 2000}",
        # Python takes neither apart. The first one ended the agent.
        "https://pages.example[/#part",
        "https://[broken",
    ]
    results = [_result(address, "Refused") for address in refused]
    results += [_result(f"{PAGE}/{n}", "A page") for n in range(MAX_PAGES + 5)]
    provider.answers["/v1/messages"] = _answer(results, _text("Many."))
    events: list[Event] = []
    [returned] = await _ask(settings, "Which one?", events=events)
    [event] = events
    assert isinstance(event, WebSearched)
    assert len(event.data.pages) == MAX_PAGES
    assert "Refused" not in returned.model_response_str()


async def test_without_the_setting_no_agent_searches(
    settings: Settings, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(f"{PREFIX}SEARCH_MODEL")
    [returned] = await _ask(Settings(), "Which one?")
    assert "does not use the web" in returned.model_response_str()
    assert provider.requests == []


@pytest.mark.usefixtures("settings")
@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("other", "no model with the name other"),
        ("chat", "Only the protocol of Anthropic can"),
        ("gateway", "Only the protocol of Anthropic can"),
        ("bare", "has no key"),
    ],
)
def test_a_model_that_cannot_search_is_refused_with_a_reason(
    name: str,
    reason: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    models = {
        "chat": {"way": "direct", "name": "openai-chat:m", "key": "k"},
        "bare": {"way": "direct", "name": "anthropic:m"},
        "gateway": {"way": "gateway", "name": "m"},
    }
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps(models))
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", name)
    with pytest.raises(ModelNameError, match=reason):
        searcher_for(Settings())
    # The worker works all the same.
    assert look_for_searcher(Settings()) is None
    assert reason in caplog.text


def test_a_provider_can_be_asked_directly(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = {"way": "direct", "name": "anthropic:m", "key": "k"}
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps({"default": entry}))
    searcher = searcher_for(Settings())
    assert isinstance(searcher, AnthropicModel)
    assert searcher.base_url.rstrip("/") == "https://api.anthropic.com"


async def test_a_model_that_is_asked_directly_searches_without_a_program(
    settings: Settings, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = {"way": "direct", "name": "anthropic:claude-sonnet-5-6", "key": "k"}
    entry |= {"address": provider.address}
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps({"default": entry}))
    [returned] = await _ask(Settings(), "Which release is the newest?")
    assert returned.outcome == "success"
    [(_, _, body)] = provider.requests
    assert body["tools"][0]["allowed_callers"] == ["direct"]


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The addresses that were fetched. A page holds as many lines as it needs."""
    asked = []

    async def fetch(address: str) -> Page:
        asked.append(address)
        if address.endswith("away"):
            raise PageError("Its server answered with status 404.")
        return Page(address, ["Title", *["a" * 999] * 50])

    monkeypatch.setattr("benethos_officina_worker.turns.web.fetch", fetch)
    return asked


def _web(find: Any) -> WebOfAgent:
    return WebOfAgent(Mock(), Mock(), find)


async def _read(web: WebOfAgent, address: str, **lines: int) -> str:
    context: Any = Mock(deps=Surroundings(Mock(), Mock(), web=web))
    return await read_page(context, address, **lines)


async def test_a_page_that_the_run_found_is_read_in_parts(fetched: list[str]) -> None:
    web = _web(AsyncMock(return_value=True))
    first = (await _read(web, f"{PAGE}#part")).splitlines()
    assert f"come from outside, from {PAGE}" in first[0]
    assert first[1] == "1\tTitle"
    assert first[-1] == "[The page goes on at line 21. It has 51 lines.]"
    second = await _read(web, PAGE, first_line=21, most_lines=1)
    assert second.splitlines()[1].startswith("21\taaa")
    # Reading on asks nobody again.
    assert fetched == [PAGE]
    for lines in ({"first_line": 0}, {"most_lines": 0}, {"first_line": 52}):
        with pytest.raises(ToolFailed):
            await _read(web, PAGE, **lines)


@pytest.mark.parametrize(
    "address", [PAGE, "http://127.0.0.1/", "file:///etc/hosts", "", "a page"]
)
async def test_no_other_address_is_read(address: str, fetched: list[str]) -> None:
    with pytest.raises(ToolFailed, match="No search of this run"):
        await _read(_web(NOBODY), address)
    assert fetched == []


async def test_an_address_that_python_refuses_does_not_end_the_agent(
    fetched: list[str],
) -> None:
    with pytest.raises(ToolFailed, match="not valid"):
        await _read(_web(NOBODY), "http://[#top")
    assert fetched == []


async def test_a_page_of_this_turn_is_known_at_once(
    settings: Settings, fetched: list[str]
) -> None:
    searcher = searcher_for(settings)
    assert searcher is not None
    web = WebOfAgent(searcher, AsyncMock(), NOBODY)
    with override_allow_model_requests(True):
        await web.search("1", "Which one?")
    assert "Title" in await _read(web, OTHER)


async def test_a_turn_has_a_limit_of_pages(fetched: list[str]) -> None:
    web = _web(AsyncMock(return_value=True))
    with pytest.raises(ToolFailed, match="cannot be read. Its server answered"):
        await _read(web, f"{PAGE}/away")
    for number in range(MAX_READ - 1):
        await _read(web, f"{PAGE}/{number}")
    with pytest.raises(ToolFailed, match="You have read 5 pages"):
        await _read(web, OTHER)
    assert len(fetched) == MAX_READ
