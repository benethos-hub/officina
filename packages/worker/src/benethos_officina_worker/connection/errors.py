"""How NATS or the server can be away."""

from __future__ import annotations

from nats.errors import ConnectionClosedError

from benethos_officina_worker.shared.errors import (
    ConnectionGoneError,
    ServerConnectionError,
)


class ServerAwayError(ServerConnectionError):
    """The server or NATS does not answer. A later attempt can succeed."""


def broken(error: Exception) -> ServerConnectionError:
    """Say in the words of the worker how the connection failed.

    The client opens a lost connection again by itself. It closes one for good after
    most errors that NATS reports, such as a password that no longer holds.
    """
    if isinstance(error, ConnectionClosedError):
        return ConnectionGoneError("NATS closed the connection for good.")
    return ServerAwayError(f"The connection to NATS failed: {type(error).__name__}.")
