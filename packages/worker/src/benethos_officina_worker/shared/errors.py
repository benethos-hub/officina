"""The errors of the connection that end a turn or the worker."""

from __future__ import annotations


class ServerConnectionError(Exception):
    """The server could not be reached or did not do what it was asked."""


class TurnOverError(Exception):
    """A newer turn of the agent began, or the agent is at its end."""
