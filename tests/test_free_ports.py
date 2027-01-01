"""The port of a server that a test starts belongs to that test."""

from __future__ import annotations

import asyncio
import errno
import socket
import sys

import pytest


@pytest.mark.skipif(sys.platform != "linux", reason="A test keeps its port on Linux.")
def test_no_other_program_gets_the_port_of_a_test(free_port: int) -> None:
    with socket.socket() as other, pytest.raises(OSError) as refused:
        other.bind(("127.0.0.1", free_port))

    assert refused.value.errno == errno.EADDRINUSE


async def test_the_server_of_a_test_listens_at_its_port_again_and_again(
    free_port: int,
) -> None:
    for _ in range(2):
        async with await asyncio.start_server(_greet, "127.0.0.1", free_port):
            reader, writer = await asyncio.open_connection("127.0.0.1", free_port)
            assert await reader.read() == b"hello"
            writer.close()
            await writer.wait_closed()


async def _greet(_: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    writer.write(b"hello")
    await writer.drain()
    writer.close()
