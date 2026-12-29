"""A logical name leads to a model, through the gateway or directly."""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai import Agent
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel

from agent_xt_agents.models import ModelNameError, model_for, searcher_for
from agent_xt_agents.shared.settings import Settings
from agent_xt_agents.web.search import search

PREFIX = "AGENT_XT_WORKER_"
MODELS = {
    "small": {"way": "gateway", "name": "small-model"},
    "large": {"way": "direct", "name": "anthropic:large-model", "key": "a-key"},
    "wrong": {"way": "direct", "name": "nobody:model", "key": "a-key"},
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
    assert isinstance(model, OpenAIChatModel)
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
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", "small")
    searcher = searcher_for(Settings())
    assert searcher is not None
    with override_allow_model_requests(True):
        await search(searcher, "Which one?")
    [request] = provider.requests
    assert request[1]["authorization"] == f"Bearer {key}"
    assert "marked" not in json.dumps(request)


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
    ],
)
def test_an_entry_that_does_not_fit_is_refused_with_a_reason(
    entry: dict[str, Any], reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, **entry)
    with pytest.raises(ModelNameError, match=reason):
        model_for("one", settings)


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
