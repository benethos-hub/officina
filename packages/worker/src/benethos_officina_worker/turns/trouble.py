"""Tell the trouble with a provider or a gateway from a fault of the request."""

from __future__ import annotations

from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelHTTPError,
    ModelNotFoundError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelRequestRejectedError,
    ModelServerError,
    ModelUnavailableError,
)

from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_worker.models import is_spent, is_unknown

# What can be over in a while. An overload and a time that ran out belong to these.
_PASSES = (
    ModelConnectionError,
    ModelRateLimitError,
    ModelServerError,
    ModelUnavailableError,
)
# What has a status, or names the request as the reason. The rest is an answer that
# cannot be used, such as an empty one or one that breaks the protocol.
_REFUSED = (ModelHTTPError, ModelRequestRejectedError)


def pause_reason(error: Exception) -> PauseReason | None:
    """Return why an agent pauses after an error, or ``None`` when it has to fail.

    It pauses when the same request can be answered once somebody has put the gateway or
    the account in order, or once time has passed.
    """
    if not isinstance(error, ModelAPIError):
        return None
    if isinstance(error, ModelQuotaExceededError) or is_spent(error):
        return "money"
    # A gateway can refuse a name with the status of a refused key.
    if isinstance(error, ModelNotFoundError) or is_unknown(error):
        return "model"
    if isinstance(error, ModelAuthenticationError):
        return "key"
    if isinstance(error, _PASSES) or not isinstance(error, _REFUSED):
        return "provider_away"
    return None
