"""The settings of a worker, read from environment variables.

The name of each variable is ``OFFICINA_WORKER_`` and the name of the field
in capital letters.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from benethos_officina_common.descriptions.agent_types import Effort
from benethos_officina_common.messaging.signs import MAX_SIGN_INTERVAL
from benethos_officina_common.messaging.subjects import DEFAULT_PREFIX, all_events


def _is_token(prefix: str) -> str:
    all_events(prefix)  # Refuses a prefix that is no token of a subject.
    return prefix


# The instructions, the task and a summary have to fit well below it.
CompactAt = (
    Annotated[int, Field(ge=5_000)] | Annotated[str, Field(pattern=r"^[1-9][0-9]%$")]
)


class ModelEntry(BaseModel):
    """What stands behind a logical name.

    ``gateway`` asks the gateway for the model of this name. ``direct``
    asks a provider. Its name then has the form ``provider:model``, and the
    entry holds the key. ``address`` is for a server of one's own. When that
    one takes no key, ``needs_key`` says so.

    The gateway is asked with the protocol of OpenAI, unless ``protocol`` names that
    of Anthropic. ``model`` is then the real name of the model, since the name at the
    gateway says nothing about it. ``cache`` is how long the provider of a Claude model
    keeps a prompt, on both ways.

    ``context_window`` is how many tokens the context of the model holds, for a model
    that the library does not know. ``streams`` says that its server can send an
    answer in parts.

    ``efforts`` are the levels of effort that the model takes. The library knows them
    for a Claude model. ``effort`` is the level for a request that names none, or one
    that the model lacks. ``max_output`` is the most tokens of one answer.

    ``sees`` says whether the model takes pictures. Without it a Claude model does and
    any other does not.

    ``compact_at`` is how many tokens the context of an agent has when its history is
    compacted, or that number as a share of the context window, such as ``60%``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    way: Literal["gateway", "direct"]
    name: str
    key: SecretStr | None = None
    address: str | None = None
    needs_key: bool = True
    protocol: Literal["openai", "anthropic"] | None = None
    model: str | None = None
    cache: Literal["5m", "1h"] | None = None
    context_window: Annotated[int, Field(ge=1)] | None = None
    streams: bool = True
    efforts: Annotated[tuple[Effort, ...], Field(min_length=1)] | None = None
    effort: Effort | None = None
    max_output: Annotated[int, Field(ge=1)] | None = None
    sees: bool | None = None
    compact_at: CompactAt | None = None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OFFICINA_WORKER_",
        frozen=True,
        # The text of an error would hold the values of other settings.
        hide_input_in_errors=True,
    )

    nats_address: str
    nats_user: str
    nats_password: SecretStr
    subject_prefix: Annotated[str, AfterValidator(_is_token)] = DEFAULT_PREFIX
    # Needed for the models that are reached through the gateway.
    gateway_address: str | None = None
    gateway_key: SecretStr | None = None
    # The image of the sandbox, in which the commands of agents run. Without it the
    # worker runs none.
    sandbox_image: Annotated[str, Field(pattern="^[A-Za-z0-9]")] | None = None
    # The logical name of the model whose provider searches the web. Without it no
    # agent searches.
    search_model: str = ""
    # The seconds between two signs that a model is at work on an answer.
    sign_interval: Annotated[float, Field(gt=0, le=MAX_SIGN_INTERVAL)] = 3
    # The seconds in which a model is asked again while its provider is away. The
    # agent pauses after that.
    repeat_within: Annotated[float, Field(ge=0)] = 600
    # The logical name of each model, as JSON.
    models: dict[str, ModelEntry]
