"""Turn the logical name of a model into a model of Pydantic AI.

An agent names its model by a logical name. The settings say what stands
behind it. This is the only module that knows a gateway or a provider, so
another gateway or none is a change of the settings and of this module.
"""

from __future__ import annotations

from pydantic_ai.exceptions import UserError
from pydantic_ai.models import Model, infer_model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.litellm import LiteLLMProvider

from agent_xt_agents.shared.settings import Settings


class ModelNameError(Exception):
    """No model can be built for a logical name."""


def model_for(name: str, settings: Settings) -> Model:
    """Return the model behind a logical name. It sends no request."""
    entry = settings.models.get(name)
    if entry is None:
        known = ", ".join(sorted(settings.models)) or "none"
        raise ModelNameError(
            f"There is no model with the name {name}. Known names: {known}."
        )
    if entry.way == "gateway":
        return _through_gateway(entry.name, settings)
    try:
        return infer_model(entry.name)
    except UserError as error:
        raise ModelNameError(f"The model {name} cannot be used. {error}") from None


def _through_gateway(name: str, settings: Settings) -> Model:
    if settings.gateway_address is None or settings.gateway_key is None:
        raise ModelNameError(
            "A model behind the gateway needs the variables"
            " AGENT_XT_WORKER_GATEWAY_ADDRESS and AGENT_XT_WORKER_GATEWAY_KEY."
        )
    provider = LiteLLMProvider(
        api_base=settings.gateway_address,
        api_key=settings.gateway_key.get_secret_value(),
    )
    return OpenAIChatModel(name, provider=provider)
