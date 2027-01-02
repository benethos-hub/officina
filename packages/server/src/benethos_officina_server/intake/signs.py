"""Take the signs of the workers."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from nats.aio.client import Client
from nats.aio.msg import Msg

from benethos_officina_common.messages import ContractError, Message, from_bytes
from benethos_officina_common.messaging.signs import RequestSign, WorkerSign
from benethos_officina_common.messaging.subjects import show_sign, show_worker
from benethos_officina_server.data.messaging.connection import wait_until_known

Sign = TypeVar("Sign", bound=Message)

_log = logging.getLogger(__name__)


async def take_signs(
    client: Client, prefix: str, take: Callable[[RequestSign], Awaitable[None]]
) -> None:
    """Hand on each sign of an answer until the connection closes."""
    await _take(client, show_sign(prefix), RequestSign, take)


async def take_worker_signs(
    client: Client, prefix: str, take: Callable[[WorkerSign], Awaitable[None]]
) -> None:
    """Hand on each sign that a worker is there until the connection closes."""
    await _take(client, show_worker(prefix), WorkerSign, take)


async def _take(
    client: Client,
    subject: str,
    form: type[Sign],
    take: Callable[[Sign], Awaitable[None]],
) -> None:
    """Hand each sign on. One that fails is dropped."""

    async def hand_on(message: Msg) -> None:
        try:
            await take(from_bytes(form, message.data))
        except ContractError:
            _log.warning("A sign does not follow the contract and is dropped.")
        except Exception as error:
            _log.warning("A sign was dropped: %s", type(error).__name__)

    # Without a group, so every server gets each sign. It keeps them in memory.
    await client.subscribe(subject, cb=hand_on)
    await wait_until_known(client)
