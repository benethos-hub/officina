"""How far an answer is reaches the pages and no storage."""

from __future__ import annotations

import asyncio
from contextlib import closing
from typing import Any
from uuid import uuid4

import pytest
from nats.aio.client import Client

from benethos_officina_common.messages import to_bytes
from benethos_officina_common.messaging.signs import SIGN_LASTS, RequestSign
from benethos_officina_common.messaging.subjects import show_sign
from benethos_officina_server.data.messaging.connection import connect
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.signs import Signs
from benethos_officina_server.intake.signs import take_signs
from given_times import Clock


def _sign(family: Any, **fields: Any) -> RequestSign:
    known = {
        "run_id": family.run_id,
        "agent_id": family.root,
        "turn": 1,
        "phase": "thinks",
        "seconds": 4,
        "tokens": 250,
    }
    return RequestSign(**known | fields)


def _known(live: Live) -> list[RequestSign]:
    """Return what a page gets that opens now."""
    with live.changes() as changes:
        return [sign for sign, _ in changes._signs.values()]


async def test_a_page_that_opens_later_gets_the_newest_sign(
    database: Database, live: Live, family: Any, sign_clock: Clock
) -> None:
    signs = Signs(database, live)
    await signs.take(_sign(family, phase="waits", tokens=0))
    await signs.take(_sign(family))
    assert _known(live) == [_sign(family)]
    # The time that went by since counts too.
    sign_clock.now += 5.5
    assert _known(live) == [_sign(family, seconds=9)]
    # Its worker is lost.
    sign_clock.now += SIGN_LASTS
    assert _known(live) == []


async def test_a_request_that_is_over_has_no_sign(
    database: Database, live: Live, family: Any, sign_clock: Clock
) -> None:
    signs = Signs(database, live)
    await signs.take(_sign(family))
    await family.finish(family.root)
    # One that comes late is of a turn that has ended.
    await signs.take(_sign(family, seconds=9))
    assert _known(live) == [_sign(family)]
    await signs.take(_sign(family, phase=None))
    assert _known(live) == []


async def test_a_sign_of_no_open_turn_is_not_shown(
    database: Database, live: Live, family: Any
) -> None:
    signs = Signs(database, live)
    for wrong in ({"turn": 2}, {"run_id": uuid4()}, {"agent_id": uuid4()}):
        await signs.take(_sign(family, **wrong))
    assert _known(live) == []


async def test_a_slow_page_gets_the_newest_sign_alone(live: Live, family: Any) -> None:
    with live.changes() as changes:
        for seconds in (1, 2, 3):
            live.show(_sign(family, seconds=seconds))
        assert await changes.next() == _sign(family, seconds=3)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.05):
                await changes.next()


async def test_nats_knows_the_subscription_before_the_server_goes_on(
    free_port: int,
) -> None:
    """A sign that a worker sends right after that is not lost."""
    said: list[bytes] = []

    async def answer(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Stand in for NATS, which answers one command after the other."""
        with closing(writer):
            writer.write(b'INFO {"max_payload": 1024}\r\n')
            while line := await reader.readline():
                said.append(line.split()[0])
                if said[-1] == b"PING":
                    writer.write(b"PONG\r\n")

    async def take(_: RequestSign) -> None:
        """No sign comes here."""

    async with (
        await asyncio.start_server(answer, "127.0.0.1", free_port),
        connect(f"nats://127.0.0.1:{free_port}", "server", "a") as client,
    ):
        await take_signs(client, "a", take)
        # A round trip that began before the subscription says nothing about it.
        assert b"PING" in said[said.index(b"SUB") :]


async def test_the_signs_of_a_worker_arrive_in_their_order(
    nats_client: Client,
    worker_client: Client,
    subject_prefix: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    taken: list[int] = []
    done = asyncio.Event()

    async def take(sign: RequestSign) -> None:
        taken.append(sign.seconds)
        if sign.seconds == 2:
            raise RuntimeError("private words")
        if sign.phase is None:
            done.set()

    await take_signs(nats_client, subject_prefix, take)
    subject = show_sign(subject_prefix)
    known = {"run_id": uuid4(), "agent_id": uuid4(), "turn": 1, "tokens": 0}
    await worker_client.publish(subject, b"private words")
    for seconds, phase in ((1, "waits"), (2, "thinks"), (3, None)):
        sign = RequestSign(**known, seconds=seconds, phase=phase)
        await worker_client.publish(subject, to_bytes(sign))
    async with asyncio.timeout(5):
        await done.wait()
    # One that is broken or fails holds up no other one.
    assert taken == [1, 2, 3]
    assert "RuntimeError" in caplog.text
    assert "private" not in caplog.text
