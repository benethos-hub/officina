"""Say what an agent failed with, without the words of a provider."""

from __future__ import annotations

from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelHTTPError,
    UnexpectedModelBehavior,
)


def name_of(error: Exception) -> str:
    """Return the name of the kind of an error."""
    # The library has a class of its own for each kind that came with a status.
    return type(error).__name__.removeprefix("_HTTP")


def told_of(error: Exception) -> str:
    """Return what a person and other agents read of an error.

    What a provider or a gateway answered is left out. It can hold a part of a key or an
    address, and the model of the agent above can be at another provider.
    """
    if isinstance(error, ModelHTTPError):
        return (
            f"The model did not answer. The status was {error.status_code}"
            f" ({name_of(error)})."
        )
    if isinstance(error, ModelAPIError):
        return f"The model did not answer ({name_of(error)})."
    if isinstance(error, UnexpectedModelBehavior):
        return error.message
    return str(error)
