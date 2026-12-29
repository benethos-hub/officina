"""A logical name leads to a model, through the gateway or directly."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai import Agent
from pydantic_ai.direct import model_request
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter, ModelRequest
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.anthropic import (
    AnthropicModel,
    AnthropicStaleThinkingBlockWarning,
)
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel

from agent_xt_agents.models import ModelNameError, marked, model_for, searcher_for
from agent_xt_agents.shared.caller import CALLER
from agent_xt_agents.shared.marks import Marks
from agent_xt_agents.shared.settings import Settings
from agent_xt_agents.web.search import search

PREFIX = "AGENT_XT_WORKER_"
QUESTION: list[ModelMessage] = [ModelRequest.user_text_prompt("Hello.")]
MODELS = {
    "small": {"way": "gateway", "name": "small-model"},
    "large": {"way": "direct", "name": "anthropic:large-model", "key": "a-key"},
    "wrong": {"way": "direct", "name": "nobody:model", "key": "a-key"},
}
# An entry of the gateway for a Claude model.
CLAUDE = {
    "way": "gateway",
    "name": "small-model",
    "protocol": "anthropic",
    "model": "claude-haiku-5-5",
}
# What the libraries of the providers read from the environment by themselves.
SURROUNDINGS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_CUSTOM_HEADERS",
    "OPENAI_API_KEY",
    "OPENAI_ADMIN_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_CUSTOM_HEADERS",
    "OPENAI_ORG_ID",
    "OPENAI_PROJECT_ID",
)


@pytest.fixture
def secret(monkeypatch: pytest.MonkeyPatch) -> str:
    """Set the variables of a worker. Each secret holds this text."""
    secret = uuid4().hex
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://nats.example")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "worker")
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", secret)
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", "http://gateway.example:4000")
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", secret)
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps(MODELS))
    return secret


@pytest.fixture
def surroundings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fill the variables with values that a request would show."""
    for name in SURROUNDINGS:
        value = "marked"
        if name.endswith("_HEADERS"):
            value = "x-marked: marked\nAuthorization: marked\nx-api-key: marked"
        elif name.endswith("_URL"):
            value = "http://marked.example"
        monkeypatch.setenv(name, value)


def _settings(monkeypatch: pytest.MonkeyPatch, **entry: Any) -> Settings:
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps({"one": entry}))
    return Settings()


def test_a_gateway_entry_points_at_the_address_of_the_settings(secret: str) -> None:
    model = model_for("small", Settings())
    assert isinstance(model, WrapperModel)
    assert isinstance(model.wrapped, OpenAIChatModel)
    assert model.model_name == "small-model"
    assert model.system == "litellm"
    assert (model.base_url or "").startswith("http://gateway.example:4000")


def test_a_direct_entry_leads_to_the_named_provider(secret: str) -> None:
    model = model_for("large", Settings())
    assert isinstance(model, AnthropicModel)
    assert model.model_name == "large-model"


def test_an_unknown_name_lists_the_known_ones(secret: str) -> None:
    with pytest.raises(ModelNameError, match="Known names: large, small, wrong."):
        model_for("huge", Settings())


def test_an_unknown_provider_is_refused(secret: str) -> None:
    with pytest.raises(ModelNameError, match="The model wrong cannot be used"):
        model_for("wrong", Settings())


@pytest.mark.parametrize("name", ["GATEWAY_ADDRESS", "GATEWAY_KEY"])
def test_the_gateway_is_needed_for_its_models_only(
    name: str, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(PREFIX + name)
    model_for("large", Settings())
    with pytest.raises(ModelNameError, match=PREFIX + name):
        model_for("small", Settings())


@pytest.mark.usefixtures("secret", "surroundings")
@pytest.mark.parametrize(
    ("entry", "path"),
    [
        ({"way": "gateway", "name": "m"}, "/chat/completions"),
        (CLAUDE, "/v1/messages"),
        ({"way": "direct", "name": "openai-chat:m"}, "/chat/completions"),
        ({"way": "direct", "name": "openai:m"}, "/responses"),
        ({"way": "direct", "name": "anthropic:m"}, "/v1/messages"),
    ],
)
async def test_nothing_of_the_surroundings_shows_in_a_request(
    entry: dict[str, str], path: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = uuid4().hex
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", key)
    own = {} if entry["way"] == "gateway" else {"key": key, "address": provider.address}
    model = model_for("one", _settings(monkeypatch, **entry, **own))
    with override_allow_model_requests(True):
        result = await Agent(model).run("Hello.")
    assert result.output == "Done."
    [(asked, headers, body)] = provider.requests
    assert asked.partition("?")[0] == path
    assert key in (headers.get("x-api-key"), headers.get("authorization", "")[7:])
    sent = json.dumps([asked, headers, body])
    assert "marked" not in sent
    assert not {"openai-organization", "openai-project"} & headers.keys()


@pytest.mark.usefixtures("secret", "surroundings")
async def test_nothing_of_the_surroundings_shows_in_a_search(
    provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = uuid4().hex
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", f"{provider.address}/v1")
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", key)
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", "one")
    searcher = searcher_for(_settings(monkeypatch, **CLAUDE))
    assert searcher is not None
    with override_allow_model_requests(True):
        await search(searcher, "Which one?")
    [request] = provider.requests
    assert key in (request[1].get("x-api-key"), request[1]["authorization"][7:])
    assert "marked" not in json.dumps(request)


MARKS = Marks(run=uuid4(), agent=uuid4(), project=uuid4())
IDS = {"run": MARKS.run, "agent": MARKS.agent, "project": MARKS.project}


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize("way", ["agent", "claude", "search"])
@pytest.mark.parametrize("project", [MARKS.project, None])
async def test_a_request_through_the_gateway_carries_the_ids(
    way: str, project: UUID | None, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", "one")
    entry = CLAUDE if way != "agent" else {"way": "gateway", "name": "m"}
    settings = _settings(monkeypatch, **entry)
    model = searcher_for(settings) if way == "search" else model_for("one", settings)
    assert model is not None
    marks = replace(MARKS, project=project)
    with override_allow_model_requests(True):
        # The second one is for another agent and carries its own id.
        await model_request(marked(model, marks), QUESTION)
        await model_request(marked(model, replace(marks, agent=marks.run)), QUESTION)
    known = {name: str(one) for name, one in IDS.items() if one is not None}
    if project is None:
        del known["project"]
    carried = [
        json.loads(headers["x-litellm-spend-logs-metadata"])
        for _, headers, _ in provider.requests
    ]
    assert carried == [known, known | {"agent": str(MARKS.run)}]
    for _, headers, body in provider.requests:
        assert headers["user-agent"] == CALLER
        # The ids stand in that one header. LiteLLM hands on to the provider what the
        # body says about a user.
        del headers["x-litellm-spend-logs-metadata"]
        assert not [one for one in known.values() if one in json.dumps([headers, body])]
        assert not {"metadata", "user", "safety_identifier"} & body.keys()


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize("name", ["openai-chat:m", "anthropic:m"])
async def test_a_request_to_a_provider_carries_no_id(
    name: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = {"way": "direct", "name": name, "key": "k", "address": provider.address}
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    with override_allow_model_requests(True):
        await model_request(model, QUESTION)
    [request] = provider.requests
    assert CALLER not in json.dumps(request)
    assert not [one for one in IDS.values() if str(one) in json.dumps(request)]


@pytest.mark.usefixtures("secret", "surroundings")
@pytest.mark.parametrize(
    ("name", "address"),
    [
        ("anthropic:m", "https://api.anthropic.com"),
        ("openai:m", "https://api.openai.com/v1"),
        ("openai-chat:m", "https://api.openai.com/v1"),
    ],
)
def test_a_direct_entry_without_an_address_leads_to_the_provider(
    name: str, address: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, way="direct", name=name, key="a-key")
    assert (model_for("one", settings).base_url or "").rstrip("/") == address


@pytest.mark.usefixtures("secret", "surroundings")
async def test_a_server_of_ones_own_can_do_without_a_key(
    provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(
        monkeypatch,
        way="direct",
        name="openai-chat:m",
        address=provider.address,
        needs_key=False,
    )
    with override_allow_model_requests(True):
        await Agent(model_for("one", settings)).run("Hello.")
    [(_, headers, _)] = provider.requests
    assert headers["authorization"] == "Bearer no-key"


@pytest.mark.usefixtures("secret", "surroundings")
@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        ({"way": "direct", "name": "anthropic:m"}, "has no key"),
        ({"way": "direct", "name": "openai:m", "key": ""}, "has no key"),
        ({"way": "direct", "name": "m", "key": "k"}, "the form provider:model"),
        ({"way": "direct", "name": "groq:m", "key": "k"}, "Known providers"),
        (
            {"way": "direct", "name": "openai:m", "needs_key": False},
            "an address of its own",
        ),
        (
            {
                "way": "direct",
                "name": "anthropic:m",
                "address": "http://a.example",
                "needs_key": False,
            },
            "the protocol of OpenAI",
        ),
        ({"way": "gateway", "name": "m", "key": "k"}, "Only the way direct"),
        ({"way": "gateway", "name": "m", "address": "http://a.example"}, "Only the"),
        ({"way": "gateway", "name": "m", "protocol": "anthropic"}, "the real name"),
        ({"way": "gateway", "name": "m", "cache": "1h"}, "protocol of Anthropic"),
        ({"way": "gateway", "name": "m", "model": "n"}, "protocol of Anthropic"),
        (
            {"way": "direct", "name": "anthropic:m", "key": "k", "cache": "5m"},
            "Only the way gateway",
        ),
    ],
)
def test_an_entry_that_does_not_fit_is_refused_with_a_reason(
    entry: dict[str, Any], reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, **entry)
    with pytest.raises(ModelNameError, match=reason):
        model_for("one", settings)


@pytest.fixture
def through_gateway(
    secret: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Let the stand-in be the gateway."""
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize(
    ("cache", "kept"), [({}, "5m"), ({"cache": "5m"}, "5m"), ({"cache": "1h"}, "1h")]
)
async def test_a_claude_model_keeps_the_prompt_in_the_cache(
    cache: dict[str, str], kept: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = model_for("one", _settings(monkeypatch, **CLAUDE, **cache))
    with override_allow_model_requests(True):
        await Agent(marked(model, MARKS), instructions="Be short.").run("Hello.")
    [(_, _, body)] = provider.requests
    assert body["cache_control"] == {"type": "ephemeral", "ttl": kept}


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize(
    "real", ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]
)
async def test_the_real_name_sets_the_longest_answer(
    real: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = model_for("one", _settings(monkeypatch, **CLAUDE | {"model": real}))
    with override_allow_model_requests(True):
        await model_request(model, QUESTION)
    [(_, _, body)] = provider.requests
    # The gateway knows the model under its own name.
    assert body["model"] == "small-model"
    assert body["max_tokens"] == 128_000


@pytest.mark.usefixtures("through_gateway")
async def test_an_agent_goes_on_when_its_instructions_have_changed(
    provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    thinking = {"type": "thinking", "thinking": "", "signature": "a-signature"}
    answer = provider.answers["/v1/messages"]
    answer["content"] = [thinking, {"type": "text", "text": "Done."}]
    model = marked(model_for("one", _settings(monkeypatch, **CLAUDE)), MARKS)
    refusal = "messages.1: The block is bound to a different conversation."
    error = {"type": "invalid_request_error", "message": refusal}
    with override_allow_model_requests(True):
        first = await Agent(model, instructions="Be short.").run("Hello.")
        # The steps of an agent are stored as JSON between its turns.
        stored = ModelMessagesTypeAdapter.validate_json(first.all_messages_json())
        provider.refusals.append({"type": "error", "error": error})
        with pytest.warns(AnthropicStaleThinkingBlockWarning):
            result = await Agent(model, instructions="Be long.").run(
                "Go on.", message_history=stored
            )
    assert result.output == "Done."
    _, refused, taken = provider.requests
    for _, headers, body in (refused, taken):
        assert body["messages"][1]["content"][0] == thinking
        assert str(MARKS.run) in headers["x-litellm-spend-logs-metadata"]
    binding = taken[2]["thinking"]["block_binding"]
    assert binding == {"prefix_mismatch_behavior": "drop_block"}


@pytest.mark.parametrize("name", ["anthropic:m", "nobody:m", "openai:m"])
def test_the_key_of_an_entry_shows_nowhere(
    name: str, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, way="direct", name=name, key=secret)
    texts = [str(settings), repr(settings), settings.model_dump_json()]
    try:
        texts.append(repr(model_for("one", settings)))
    except ModelNameError as error:
        texts.append(str(error))
    monkeypatch.setenv(
        f"{PREFIX}MODELS",
        json.dumps({"one": {"way": "direct", "key": secret, "other": secret}}),
    )
    with pytest.raises(ValidationError) as failure:
        Settings()
    assert all(secret not in text for text in [*texts, str(failure.value)])


def test_the_text_of_the_settings_holds_no_secret(secret: str) -> None:
    settings = Settings()
    for text in (str(settings), repr(settings), settings.model_dump_json()):
        assert secret not in text


def test_a_refused_mapping_does_not_show_the_other_settings(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}MODELS", '{"small": {"way": "elsewhere"}}')
    with pytest.raises(ValidationError) as failure:
        Settings()
    assert secret not in str(failure.value)
