"""Take the files that a person sends before the text that they go along with."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.messaging.files import parts_of
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.places import need_right
from benethos_officina_server.domain.projects.files import (
    FileRefusedError,
    UnknownFileError,
)
from benethos_officina_server.domain.repeating import repeat
from benethos_officina_server.domain.rights import Right, may_use_waiting
from benethos_officina_server.domain.runs.given_files import MOST_IN_ONE_PLACE
from benethos_officina_server.shared.files import GivenFile

# The layers above take this from here and not from the data.
__all__ = ["WaitingFiles"]

_WAITS_FOR: Final = timedelta(days=1)


class WaitingFiles:
    """The files that wait for a text, and what a page reads of one at a text.

    ``by`` is the user who acts or reads. Only the one who sent a file may use it.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    async def take(self, name: str, content: bytes, *, by: UUID) -> GivenFile:
        """Keep a file until a text names it. Raise ``FileRefusedError``.

        Each user has a room of their own, so nobody fills the one of another.
        """
        file = GivenFile(
            id=uuid4(),
            name=name,
            size=len(content),
            saved_at=datetime.now(UTC),
            by_id=by,
        )
        async with self._database.transaction() as data:
            # Files of one user that come at once are counted one after the other.
            await data.users.lock_one(by)
            await data.given_files.remove_older(_WAITS_FOR)
            size = await data.given_files.size_waiting(by)
            if size + file.size > MOST_IN_ONE_PLACE:
                raise FileRefusedError(
                    "Too many files wait for a text. Those that no text names are"
                    " removed after a day."
                )
            await data.given_files.add(file, content)
        return file

    async def drop(self, file_id: UUID, *, by: UUID) -> None:
        """Remove a file that waits, or raise ``UnknownFileError``."""
        async with self._database.transaction() as data:
            file = await data.given_files.lock_waiting(file_id)
            if file is None or not may_use_waiting(by, file.by_id):
                raise UnknownFileError(str(file_id))
            if not await data.given_files.remove_waiting(file_id):
                raise UnknownFileError(str(file_id))

    async def one(self, file_id: UUID, *, by: UUID) -> GivenFile:
        """Return a file by its id, or raise ``UnknownFileError``.

        While it waits its sender alone reads it. From then on it is for those who read
        the chat or the project.
        """
        async with self._database.transaction() as data:
            await need_right(
                data, Right.READ, "file", file_id, by=by, unknown=UnknownFileError
            )
            file = await data.given_files.one(file_id)
        if file is None:
            raise UnknownFileError(str(file_id))
        return file

    async def content(self, file: GivenFile) -> AsyncIterator[bytes]:
        """Return the content of a file, part by part."""
        for number in range(1, parts_of(file.size) + 1):
            async with self._database.transaction() as data:
                part = await data.files.part(file.id, number)
            if part is None:
                raise UnknownFileError(file.name)
            yield part

    async def remove_old(self) -> None:
        """Remove what waited too long."""
        async with self._database.transaction() as data:
            await data.given_files.remove_older(_WAITS_FOR)

    async def run(self, stop: asyncio.Event, *, interval: float = 3600.0) -> None:
        """Remove what waited too long, now and at intervals, until ``stop``."""
        failure = "No waiting file was removed"
        await repeat(self.remove_old, stop, interval=interval, failure=failure)
