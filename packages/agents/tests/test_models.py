"""A logical name leads to a model, through the gateway or directly."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel

from agent_xt_agents.models import ModelNameError, model_for
from agent_xt_agents.shared.settings import Settings

PREFIX = "AGENT_XT_WORKER_"
MODELS = {
    "small": {"way": "gateway", "name": "small-model"},
    "large": {"way": "direct", "name": "anthropic:large-model"},
    "wrong": {"way": "direct", "name": "nobody:model"},
}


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
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    return secret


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
