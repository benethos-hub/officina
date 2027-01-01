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
from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager
from typing import Any, get_args

from anthropic.types.beta import (
    BetaRawContentBlockDeltaEvent,
    BetaRawMessageStreamEvent,
    BetaThinkingDelta,
)
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelAPIError, UserError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    ModelResponseStreamEvent,
)
from pydantic_ai.models import (
    Model,
    ModelRequestParameters,
    StreamedResponse,
    infer_model,
)
from pydantic_ai.models.anthropic import (
    AnthropicModel,
    AnthropicModelSettings,
    AnthropicStreamedResponse,
)
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.profiles.anthropic import (
    AnthropicModelProfile,
    resolve_anthropic_effort,
)
from pydantic_ai.providers import Provider
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.litellm import LiteLLMProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from benethos_officina_common.descriptions.agent_types import Effort
from benethos_officina_worker.shared.caller import CALLER
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.shared.settings import ModelEntry, Settings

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
# With it Anthropic says in a stream about how many tokens a model has thought.
_COUNT_OF_THINKING = "thinking-token-count-2026-05-13"
# The size of a context, in tokens, at which a history is compacted when the entry of
# the model names none.
COMPACT_AT = 150_000
# Haiku costs several times as much once a prompt passes 100,000 tokens.
_COMPACT_AT_OF = {"claude-haiku": 80_000}
# The most that it is of a context window that is known.
_MOST_OF_WINDOW = 0.7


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
        settings = self._with_headers(model_settings)
        return await super().request(messages, settings, model_request_parameters)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        settings = self._with_headers(model_settings)
        async with super().request_stream(
            messages, settings, model_request_parameters, run_context
        ) as stream:
            yield stream

    def _with_headers(self, model_settings: ModelSettings | None) -> ModelSettings:
        settings = ModelSettings(**(model_settings or {}))
        settings["extra_headers"] = settings.get("extra_headers", {}) | self._headers
        return settings


class _Described(WrapperModel):
    """A model with what its entry says about it and the library does not know."""

    def __init__(self, wrapped: Model, entry: ModelEntry) -> None:
        super().__init__(wrapped)
        self.entry = entry

    @property
    def context_window(self) -> int | None:
        return self.entry.context_window or super().context_window

    @property
    def settings(self) -> ModelSettings | None:
        """What every agent with this model asks for, unless it names something else."""
        settings = ModelSettings(**(super().settings or {}))
        if self.entry.max_output is not None:
            settings["max_tokens"] = self.entry.max_output
        if self.entry.effort is not None:
            settings |= settings_for(self, self.entry.effort)
        return settings or None

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        if not self.entry.streams:
            raise NotImplementedError("The server of this model sends no parts.")
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as stream:
            yield stream


class _ClaudeStream(AnthropicStreamedResponse):
    """An answer that counts the thinking whose text the provider keeps back.

    The provider sends an estimate now and then. The library drops it.
    """

    thinking_tokens = 0

    def _map_event(
        self, event: BetaRawMessageStreamEvent
    ) -> Iterator[ModelResponseStreamEvent]:
        if isinstance(event, BetaRawContentBlockDeltaEvent) and isinstance(
            event.delta, BetaThinkingDelta
        ):
            self.thinking_tokens += event.delta.estimated_tokens or 0
        yield from super()._map_event(event)


class _Claude(AnthropicModel):
    """A Claude model whose streams count the thinking."""

    async def _process_streamed_response(
        self, *arguments: Any, **more: Any
    ) -> AnthropicStreamedResponse:
        stream = await super()._process_streamed_response(*arguments, **more)
        stream.__class__ = _ClaudeStream
        return stream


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
        return _described(_direct(entry), entry)
    except (UserError, ModelNameError) as error:
        raise ModelNameError(f"The model {name} cannot be used. {error}") from None


def effort_for(model: Model, effort: Effort | None) -> Effort | None:
    """Return the effort that a model is asked for, or ``None`` when none is.

    In place of one that the model does not take comes the one of its entry.
    """
    if effort in _efforts_of(model):
        return effort
    entry = _entry_behind(model)
    return None if entry is None else entry.effort


def settings_for(model: Model, effort: Effort) -> ModelSettings:
    """Return the settings that ask a model for an effort it takes.

    They change nothing else of a request.
    """
    if isinstance(_innermost(model), AnthropicModel):
        return AnthropicModelSettings(anthropic_effort=effort)
    return OpenAIChatModelSettings(openai_reasoning_effort=effort)


def _efforts_of(model: Model) -> set[Effort]:
    """Return the levels of effort that a model takes, as far as they are known."""
    entry, asked = _entry_behind(model), _innermost(model)
    named = None if entry is None or entry.efforts is None else set(entry.efforts)
    if not isinstance(asked, AnthropicModel):
        # A server can take a level that its model lacks and use its highest one.
        return named or set()
    profile = AnthropicModelProfile(**asked.profile)
    if not profile.get("anthropic_supports_effort", False):
        return set()
    # The library would send another effort in place of one that a model lacks.
    known: set[Effort] = {
        one
        for one in get_args(Effort)
        if one
        == resolve_anthropic_effort(
            one,
            supports_xhigh=profile.get("anthropic_supports_xhigh_effort", False),
            supports_max=profile.get("anthropic_supports_max_effort", True),
        )
    }
    return known if named is None else known & named


def _entry_behind(model: Model) -> ModelEntry | None:
    while isinstance(model, WrapperModel):
        if isinstance(model, _Described):
            return model.entry
        model = model.wrapped
    return None


def is_spent(error: ModelAPIError) -> bool:
    """Say whether the gateway refuses since its spending limit is reached.

    LiteLLM can say it with the status of a rate limit.
    """
    said = (error.provider_error_type, error.provider_error_code, error.body)
    return any("budget_exceeded" in str(one) for one in said)


def is_unknown(error: ModelAPIError) -> bool:
    """Say whether the gateway does not serve the model under its name.

    LiteLLM says it with the status of a wrong request. When the key, or a group that it
    belongs to, has a list of models, it refuses each name that is missing there as
    forbidden. It does not say then whether it knows the name.
    """
    if (error.provider_error_type or "").endswith("_model_access_denied"):
        return True
    return "Invalid model name passed in" in str(error.body)


def sees(model: Model) -> bool:
    """Say whether a model takes pictures.

    What its entry says goes first. Without that a Claude model does.
    """
    entry = _entry_behind(model)
    if entry is not None and entry.sees is not None:
        return entry.sees
    return isinstance(_innermost(model), AnthropicModel)


def compact_at(model: Model) -> int:
    """Return the size of a context at which the history of an agent is compacted."""
    entry, window = _entry_behind(model), model.context_window
    wanted = None if entry is None else entry.compact_at
    if isinstance(wanted, str):
        # The entry was refused when its window is not known.
        return int((window or 0) * int(wanted.removesuffix("%")) / 100)
    if wanted is not None:
        return wanted
    name = (entry and entry.model) or _innermost(model).model_name
    size = next(
        (size for one, size in _COMPACT_AT_OF.items() if name.startswith(one)),
        COMPACT_AT,
    )
    return size if window is None else min(size, int(window * _MOST_OF_WINDOW))


def protocol_of(model: Model) -> str:
    """Return the provider whose protocol a model is asked with."""
    return "Anthropic" if isinstance(_innermost(model), AnthropicModel) else "OpenAI"


def _innermost(model: Model) -> Model:
    while isinstance(model, WrapperModel):
        model = model.wrapped
    return model


def _described(model: Model, entry: ModelEntry) -> Model:
    said = (
        entry.context_window,
        entry.efforts,
        entry.effort,
        entry.max_output,
        entry.sees,
        entry.compact_at,
        # The gateway has a name of its own for it.
        entry.model,
    )
    if entry.streams and all(one is None for one in said):
        return model
    described = _Described(model, entry)
    if entry.effort is not None and entry.effort not in _efforts_of(described):
        raise ModelNameError(
            f"Its entry names the effort {entry.effort}, and the model does not take"
            " it. For a model that is no Claude model efforts names what it takes."
        )
    if isinstance(entry.compact_at, str) and described.context_window is None:
        raise ModelNameError(
            "Its entry names a share of the context window for compact_at, and nobody"
            " knows that window. Name it as context_window, or name a number of tokens."
        )
    return described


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
    if not isinstance(_innermost(model), AnthropicModel):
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
        return _ThroughGateway(_described(_claude_behind(entry, address, key), entry))
    if entry.model is not None or entry.cache is not None:
        raise ModelNameError(
            "Only an entry with the protocol of Anthropic takes a model and a cache."
        )
    provider = LiteLLMProvider(api_base=address, api_key=key)
    _forget_surroundings(provider)
    model = OpenAIChatModel(entry.name, provider=provider)
    return _ThroughGateway(_described(model, entry))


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
    settings = _settings_of_claude(entry)
    return _Claude(entry.name, provider=provider, profile=known, settings=settings)


def _settings_of_claude(entry: ModelEntry) -> AnthropicModelSettings:
    return AnthropicModelSettings(
        cache=entry.cache or "5m",
        # The newer models would search the web from a program that they write.
        anthropic_web_tools_allowed_callers=["direct"],
        anthropic_betas=[_COUNT_OF_THINKING],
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
            " OFFICINA_WORKER_GATEWAY_ADDRESS and OFFICINA_WORKER_GATEWAY_KEY."
        )
    address = settings.gateway_address.rstrip("/")
    return address, settings.gateway_key.get_secret_value()


def _direct(entry: ModelEntry) -> Model:
    if entry.protocol is not None or entry.model is not None:
        raise ModelNameError(
            "Only the way gateway takes a protocol and a model in an entry."
        )
    kind = entry.name.partition(":")[0]
    if kind not in ADDRESSES:
        raise ModelNameError(
            "The way direct needs a name of the form provider:model."
            f" Known providers: {', '.join(sorted(ADDRESSES))}."
        )
    if entry.cache is not None and kind != "anthropic":
        raise ModelNameError("Only the provider anthropic takes a cache in an entry.")
    provider = _provider(kind, entry.address or ADDRESSES[kind], _key(kind, entry))
    if kind == "anthropic":
        name = entry.name.removeprefix("anthropic:")
        return _Claude(name, provider=provider, settings=_settings_of_claude(entry))
    return infer_model(entry.name, provider_factory=lambda _: provider)


def _key(kind: str, entry: ModelEntry) -> str:
    if entry.needs_key:
        if entry.key is None or not entry.key.get_secret_value():
            raise ModelNameError(
                "Its entry in OFFICINA_WORKER_MODELS has no key. A key in another"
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
