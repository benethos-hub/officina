"""The Python client of the HTTP API of the server."""

from benethos_officina_client.client import Client
from benethos_officina_client.connection import (
    AnswerError,
    RefusedError,
    ServerAwayError,
    ServerError,
)

__all__ = [
    "AnswerError",
    "Client",
    "RefusedError",
    "ServerAwayError",
    "ServerError",
]
