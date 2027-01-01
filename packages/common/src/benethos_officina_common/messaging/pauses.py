"""Why an agent is paused, and what its worker says of it."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from benethos_officina_common.texts import Name, Text

# What keeps the model of an agent from answering:
# - ``provider_away``: the provider or the gateway did not answer, or had a fault of its
#   own. That can be over by itself.
# - ``money``: nothing is left to spend, or a limit is reached.
# - ``key``: the key is refused.
# - ``model``: the model, or the address, is not known there, or the key may not use the
#   model.
PauseReason = Literal["provider_away", "money", "key", "model"]


class AgentPausedData(BaseModel):
    """The last error before the pause, without the words of the provider."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    reason: PauseReason
    error: Name
    message: Text
