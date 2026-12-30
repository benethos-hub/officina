"""Take the signs of running requests from the workers."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from nats.aio.client import Client
from nats.aio.msg import Msg

from benethos_officina_common.messages import ContractError, from_bytes
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.messaging.subjects import show_sign

_log = logging.getLogger(__name__)


async def take_signs(
    client: Client, prefix: str, take: Callable[[RequestSign], Awaitable[None]]
) -> None:
    """Hand each sign on until the connection closes. One that fails is dropped."""

    async def hand_on(message: Msg) -> None:
        try:
            await take(from_bytes(RequestSign, message.data))
        except ContractError:
            _log.warning("A sign does not follow the contract and is dropped.")
        except Exception as error:
            _log.warning("A sign was dropped: %s", type(error).__name__)

    # Without a group, so every server gets each sign. It keeps them in memory.
    await client.subscribe(show_sign(prefix), cb=hand_on)
    await client.flush()
