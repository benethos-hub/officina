"""How NATS or the server can be away."""

from __future__ import annotations

from benethos_officina_worker.shared.errors import ServerConnectionError


class ServerAwayError(ServerConnectionError):
    """The server or NATS does not answer. A later attempt can succeed."""


def broken(error: Exception) -> ServerAwayError:
    return ServerAwayError(f"The connection to NATS failed: {type(error).__name__}.")
