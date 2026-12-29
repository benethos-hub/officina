"""How the connection to the server can fail."""

from __future__ import annotations


class ServerConnectionError(Exception):
    """The server could not be reached or did not do what it was asked."""


class ServerAwayError(ServerConnectionError):
    """The server or NATS does not answer. A later attempt can succeed."""


class TurnOverError(Exception):
    """A newer turn of the agent began, or the agent is at its end."""


def broken(error: Exception) -> ServerAwayError:
    return ServerAwayError(f"The connection to NATS failed: {type(error).__name__}.")
