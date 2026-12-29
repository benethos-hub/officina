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

from typing import Any

from pydantic_ai.exceptions import UserError
from pydantic_ai.models import Model, infer_model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers import Provider
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.litellm import LiteLLMProvider
from pydantic_ai.providers.openai import OpenAIProvider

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


class ModelNameError(Exception):
    """No model can be built for a logical name."""


def model_for(name: str, settings: Settings) -> Model:
    """Return the model behind a logical name. It sends no request."""
    entry = _entry(name, settings)
    try:
        if entry.way == "gateway":
            return _through_gateway(entry, settings)
        return _direct(entry)
    except (UserError, ModelNameError) as error:
        raise ModelNameError(f"The model {name} cannot be used. {error}") from None


def searcher_for(settings: Settings) -> Model | None:
    """Return the model whose provider searches the web, when the settings name one.

    The search belongs to the protocol of Anthropic. The gateway speaks it too.
    """
    name = settings.search_model
    if not name:
        return None
    entry = _entry(name, settings)
    try:
        if entry.way == "direct":
            model = _direct(entry)
        else:
            address, key = _gateway(entry, settings)
            provider = _provider("anthropic", address.removesuffix("/v1"), key)
            model = AnthropicModel(entry.name, provider=provider)
    except (UserError, ModelNameError) as error:
        raise ModelNameError(f"The model {name} cannot be used. {error}") from None
    if not isinstance(model, AnthropicModel):
        raise ModelNameError(f"The model {name} cannot search. Only Anthropic can.")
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
    provider = LiteLLMProvider(api_base=address, api_key=key)
    _forget_surroundings(provider)
    return OpenAIChatModel(entry.name, provider=provider)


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
