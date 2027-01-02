"""Ask a model again when its provider was away for a while."""

from __future__ import annotations

import asyncio
import logging

from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings

from benethos_officina_worker.turns.failures import name_of
from benethos_officina_worker.turns.trouble import pause_reason

# The seconds before the first repeated request. Each further wait is twice as long.
_FIRST_WAIT = 2.0
_LONGEST_WAIT = 60.0
# So long a request is repeated at most for which an agent waits in the middle of its
# work: for the judge of a command, and for a search of the web.
BRIEFLY = 30.0

_log = logging.getLogger(__name__)


class Repeated(WrapperModel):
    """A model that is asked again for up to ``within`` seconds after a first error.

    ``at_most`` is what the server allows, when that is less.

    An answer that broke off is thrown away. So the whole request is made again, and
    it is paid again. An error that does not pass by itself is raised at once.
    """

    def __init__(
        self,
        wrapped: Model,
        within: float,
        *,
        at_most: float | None = None,
        first_wait: float = _FIRST_WAIT,
    ) -> None:
        super().__init__(wrapped)
        self._within = within if at_most is None else min(within, at_most)
        self._first_wait = first_wait

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        now = asyncio.get_running_loop().time
        until: float | None = None
        wait = self._first_wait
        while True:
            try:
                return await self.wrapped.request(
                    messages, model_settings, model_request_parameters
                )
            except ModelAPIError as error:
                if pause_reason(error) != "provider_away":
                    raise
                if until is None:
                    until = now() + self._within
                asked = error.retry_after or 0
                left = until - now()
                if left <= 0 or asked > left:
                    raise
                pause = min(max(wait, asked), left)
                _log.warning(
                    "The provider of a model gave no answer: %s, status %s. The worker"
                    " asks again in %.0f seconds.",
                    name_of(error),
                    getattr(error, "status_code", None),
                    pause,
                )
            await asyncio.sleep(pause)
            wait = min(wait * 2, _LONGEST_WAIT)
