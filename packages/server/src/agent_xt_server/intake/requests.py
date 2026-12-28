"""Answer the requests of the workers."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from nats.aio.client import Client
from nats.aio.msg import Msg

from agent_xt_common.events import ContractError
from agent_xt_common.requests import (
    OpenRunAnswer,
    RunOpened,
    RunRefused,
    answer_to_bytes,
    request_from_bytes,
)
from agent_xt_common.subjects import open_run as open_run_subject

# Servers with the same group share the requests. One of them answers each.
_GROUP = "server"

_log = logging.getLogger(__name__)

OpenRunFunction = Callable[[str], Awaitable[UUID]]


async def answer_requests(
    client: Client, prefix: str, open_run: OpenRunFunction
) -> None:
    """Answer each request to open a run until the connection closes."""

    async def answer(message: Msg) -> None:
        # NATS lets the server reply to any subject that a request names,
        # but for those of JetStream. A worker must not reach the events or
        # the inbox of the server that way.
        if not message.reply.startswith("_INBOX."):
            _log.warning("A request names no inbox for the reply and is dropped.")
            return
        data = answer_to_bytes(await _answer_to(message.data, open_run))
        await client.publish(message.reply, data)

    await client.subscribe(open_run_subject(prefix), queue=_GROUP, cb=answer)
    # Only then the subscription is known to NATS.
    await client.flush()


async def _answer_to(message: bytes, open_run: OpenRunFunction) -> OpenRunAnswer:
    try:
        request = request_from_bytes(message)
    except ContractError:
        return RunRefused(reason="The request does not follow the contract.")
    try:
        return RunOpened(run_id=await open_run(request.task))
    except Exception as error:
        _log.error("A run could not be opened: %s", type(error).__name__)
        return RunRefused(reason="The server cannot store a run at the moment.")
