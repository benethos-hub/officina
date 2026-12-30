"""A worker connects, or gets one plain sentence."""

from __future__ import annotations

import logging
import socket
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.subjects import SubjectError
from benethos_officina_worker.connection.opening import connect
from benethos_officina_worker.shared.errors import ServerConnectionError


async def test_a_wrong_password_ends_in_an_error_that_does_not_name_it(
    nats_address: str,
    nats_worker: tuple[str, str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    wrong = uuid4().hex
    with pytest.raises(ServerConnectionError, match="refused the user") as failure:
        async with connect(nats_address, nats_worker[0], wrong, timeout=0.5):
            pass
    assert wrong not in str(failure.value)
    assert wrong not in caplog.text


async def test_an_address_without_a_server_ends_in_an_error() -> None:
    with socket.socket() as taken:
        # Bound and not listening, so nothing answers here.
        taken.bind(("127.0.0.1", 0))
        address = f"nats://127.0.0.1:{taken.getsockname()[1]}"
        with pytest.raises(ServerConnectionError, match="did not answer in time"):
            async with connect(address, "worker", "", timeout=0.5):
                pass


async def test_a_prefix_that_is_no_token_is_refused(nats_address: str) -> None:
    with pytest.raises(SubjectError):
        async with connect(nats_address, "worker", "", "a.b"):
            pass
