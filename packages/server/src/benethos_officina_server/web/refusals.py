"""The answer to a text whose files cannot go along."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException

from benethos_officina_server.domain.runs.given_files import TextFilesError


@contextmanager
def refuse_files() -> Iterator[None]:
    """Refuse a text whose files cannot go along, with the reason."""
    try:
        yield
    except TextFilesError as error:
        raise HTTPException(409, str(error)) from None
