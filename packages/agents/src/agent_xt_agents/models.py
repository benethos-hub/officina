"""Turn the logical name of a model into a model of Pydantic AI.

An agent names its model by a logical name. The settings say what stands
behind it. This is the only module that knows a gateway or a provider, so
another gateway or none is a change of the settings and of this module.

A request is built from the settings alone. The libraries of the providers
read variables of the environment by themselves, among them an address, a key
and headers. Each provider here is given its address and its key, and the rest
is taken out of its client.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic_ai.exceptions import UserError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters, infer_model
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers import Provider
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.litellm import LiteLLMProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from agent_xt_agents.shared.caller import CALLER
from agent_xt_agents.shared.marks import Marks
from agent_xt_agents.shared.settings import ModelEntry, Settings

# The providers that can be asked directly, each with the address it has when
# an entry names none. "openai-chat" speaks the older protocol of OpenAI, which
# most other servers speak as well. The other two names of OpenAI mean the newer.
ADDRESSES = {
    "anthropic": "https://api.anthropic.com",
    "openai": "https://api.openai.com/v1",
    "openai-responses": "https://api.openai.com/v1",
    "openai-chat": "https://api.openai.com/v1",
}
# The client of OpenAI refuses to work without a key. A server that needs none
# gets this text.
NO_KEY = "no-key"
# LiteLLM stores the object in this header with what a request cost. It does not
# pass it on to the provider.
_MARKS_HEADER = "x-litellm-spend-logs-metadata"


class ModelNameError(Exception):
    """No model can be built for a logical name."""


class _ThroughGateway(WrapperModel):
    """A model behind the gateway. Each request says who asks, and for whom."""

    def __init__(self, wrapped: Model, marks: Marks | None = None) -> None:
        super().__init__(wrapped)
        # The gateway counts what was spent by this name too.
        self._headers = {"User-Agent": CALLER}
        if marks is not None:
            self._headers[_MARKS_HEADER] = _as_json(marks)

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        settings = ModelSettings(**(model_settings or {}))
        settings["extra_headers"] = settings.get("extra_headers", {}) | self._headers
        return await super().request(messages, settings, model_request_parameters)


def marked(model: Model, marks: Marks) -> Model:
    """Return a model whose requests carry the marks when they go to the gateway.

    A request to a provider carries none.
    """
    if isinstance(model, _ThroughGateway):
        return _ThroughGateway(model.wrapped, marks)
    return model


def model_for(name: str, settings: Settings) -> Model:
    """Return the model behind a logical name. It sends no request."""
    entry = _entry(name, settings)
    try:
        if entry.way == "gateway":
            return _through_gateway(entry, settings)
        return _direct(entry)
    except (UserError, ModelNameError) as error:
        raise ModelNameError(f"The model {name} cannot be used. {error}") from None


def _as_json(marks: Marks) -> str:
    ids = {"run": marks.run, "agent": marks.agent, "project": marks.project}
    return json.dumps({name: str(one) for name, one in ids.items() if one is not None})


def searcher_for(settings: Settings) -> Model | None:
    """Return the model whose provider searches the web, when the settings name one.

    The search belongs to the protocol of Anthropic.
    """
    name = settings.search_model
    if not name:
        return None
    model = model_for(name, settings)
    asked = model.wrapped if isinstance(model, _ThroughGateway) else model
    if not isinstance(asked, AnthropicModel):
        raise ModelNameError(
            f"The model {name} cannot search. Only the protocol of Anthropic can, and"
            " its entry names another one."
        )
    return model


def _entry(name: str, settings: Settings) -> ModelEntry:
    entry = settings.models.get(name)
    if entry is None:
        known = ", ".join(sorted(settings.models)) or "none"
        raise ModelNameError(
            f"There is no model with the name {name}. Known names: {known}."
        )
    return entry


def _through_gateway(entry: ModelEntry, settings: Settings) -> Model:
    address, key = _gateway(entry, settings)
    if entry.protocol == "anthropic":
        return _ThroughGateway(_claude_behind(entry, address, key))
    if entry.model is not None or entry.cache is not None:
        raise ModelNameError(
            "Only an entry with the protocol of Anthropic takes a model and a cache."
        )
    provider = LiteLLMProvider(api_base=address, api_key=key)
    _forget_surroundings(provider)
    return _ThroughGateway(OpenAIChatModel(entry.name, provider=provider))


def _claude_behind(entry: ModelEntry, address: str, key: str) -> Model:
    """Return a Claude model that the gateway offers under a name of its own.

    The library knows by the real name how long an answer can be and what the model
    does with its thinking.
    """
    if not entry.model:
        raise ModelNameError(
            "An entry with the protocol of Anthropic needs the real name of the model"
            " as model, such as claude-haiku-5-5."
        )
    provider = _provider("anthropic", address.removesuffix("/v1"), key)
    known = AnthropicModel(entry.model, provider=provider).profile
    settings = AnthropicModelSettings(
        cache=entry.cache or "5m",
        # The newer models would search the web from a program that they write.
        anthropic_web_tools_allowed_callers=["direct"],
    )
    return AnthropicModel(
        entry.name, provider=provider, profile=known, settings=settings
    )


def _gateway(entry: ModelEntry, settings: Settings) -> tuple[str, str]:
    """Return the address and the key of the gateway."""
    if entry.key is not None or entry.address is not None or not entry.needs_key:
        raise ModelNameError(
            "Its way is the gateway, which has an address and a key of its own."
            " Only the way direct takes them in an entry."
        )
    if settings.gateway_address is None or settings.gateway_key is None:
        raise ModelNameError(
            "A model behind the gateway needs the variables"
            " AGENT_XT_WORKER_GATEWAY_ADDRESS and AGENT_XT_WORKER_GATEWAY_KEY."
        )
    address = settings.gateway_address.rstrip("/")
    return address, settings.gateway_key.get_secret_value()


def _direct(entry: ModelEntry) -> Model:
    if (entry.protocol, entry.model, entry.cache) != (None, None, None):
        raise ModelNameError(
            "Only the way gateway takes a protocol, a model and a cache in an entry."
        )
    kind = entry.name.partition(":")[0]
    if kind not in ADDRESSES:
        raise ModelNameError(
            "The way direct needs a name of the form provider:model."
            f" Known providers: {', '.join(sorted(ADDRESSES))}."
        )
    provider = _provider(kind, entry.address or ADDRESSES[kind], _key(kind, entry))
    return infer_model(entry.name, provider_factory=lambda _: provider)


def _key(kind: str, entry: ModelEntry) -> str:
    if entry.needs_key:
        if entry.key is None or not entry.key.get_secret_value():
            raise ModelNameError(
                "Its entry in AGENT_XT_WORKER_MODELS has no key. A key in another"
                " variable is not used."
            )
        return entry.key.get_secret_value()
    if entry.key is not None or entry.address is None or kind == "anthropic":
        raise ModelNameError(
            "Only a server with an address of its own that speaks the protocol of"
            " OpenAI can do without a key. Its entry then names no key."
        )
    return NO_KEY


def _provider(kind: str, address: str, key: str) -> Provider[Any]:
    if kind == "anthropic":
        provider = AnthropicProvider(api_key=key, base_url=address)
        provider.client._custom_headers = {}
        return provider
    openai = OpenAIProvider(api_key=key, base_url=address)
    _forget_surroundings(openai)
    return openai


def _forget_surroundings(provider: OpenAIProvider | LiteLLMProvider) -> None:
    """Take out what the client read from the environment beside address and key."""
    client = provider.client
    client.organization = None
    client.project = None
    client.admin_api_key = None
    client._custom_headers = {}
