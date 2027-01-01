"""How far an answer is reaches the pages and no storage."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import nats
import pytest
from nats.aio.client import Client

from benethos_officina_common.messages import to_bytes
from benethos_officina_common.messaging.signs import SIGN_LASTS, RequestSign
from benethos_officina_common.messaging.subjects import show_sign
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.signs import Signs
from benethos_officina_server.intake.signs import take_signs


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
        return list(changes._signs.values())


class Clock:
    """Stands still until a test moves it."""

    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """The clock of what is shown. A sign counts the seconds since it came."""
    clock = Clock()
    monkeypatch.setattr("benethos_officina_server.domain.runs.live.time", clock)
    return clock


async def test_a_page_that_opens_later_gets_the_newest_sign(
    database: Database, live: Live, family: Any, clock: Clock
) -> None:
    signs = Signs(database, live)
    await signs.take(_sign(family, phase="waits", tokens=0))
    await signs.take(_sign(family))
    assert _known(live) == [_sign(family)]
    # The time that went by since counts too.
    clock.now += 5.5
    assert _known(live) == [_sign(family, seconds=9)]
    # Its worker is lost.
    clock.now += SIGN_LASTS
    assert _known(live) == []


async def test_a_request_that_is_over_has_no_sign(
    database: Database, live: Live, family: Any, clock: Clock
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


@pytest.fixture
async def bare(
    nats_address: str, nats_worker: tuple[str, str]
) -> AsyncIterator[Client]:
    """A bare connection as the user ``worker``."""
    user, password = nats_worker
    client = await nats.connect(nats_address, user=user, password=password)
    yield client
    await client.close()


async def test_the_signs_of_a_worker_arrive_in_their_order(
    nats_client: Client,
    bare: Client,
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
    await bare.publish(subject, b"private words")
    for seconds, phase in ((1, "waits"), (2, "thinks"), (3, None)):
        sign = RequestSign(**known, seconds=seconds, phase=phase)
        await bare.publish(subject, to_bytes(sign))
    async with asyncio.timeout(5):
        await done.wait()
    # One that is broken or fails holds up no other one.
    assert taken == [1, 2, 3]
    assert "RuntimeError" in caplog.text
    assert "private" not in caplog.text
