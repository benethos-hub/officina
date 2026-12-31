"""Say to the server that this worker is there and what it can do."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Collection
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from benethos_officina_common.messaging.signs import (
    MAX_LISTED,
    WORKER_SIGN_INTERVAL,
    Below,
    WorkerSign,
)
from benethos_officina_common.texts import is_given_id
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.files.disk import Disk
from benethos_officina_worker.shared.folders import names_below

# How long a sign waits for the disk, in seconds.
_DISK_ANSWERS_WITHIN = 5.0

ListFolders = Callable[[], tuple[Below | None, Below | None]]

_log = logging.getLogger(__name__)


def sign_of(
    models: Collection[str],
    copies: Copies,
    folders: Path | None,
    *,
    searches: bool,
    disk: Disk | None,
) -> WorkerSign:
    """Return what a worker says of itself before anybody asked the disk."""
    # The settings take a name that no type can give. Nobody asks for that model.
    not_listed = Below(names=(), whole=False)
    named = sorted(name for name in models if is_given_id(name))
    return WorkerSign(
        worker_id=uuid4(),
        models=tuple(named[:MAX_LISTED]),
        searches_web=searches,
        runs_commands=copies.runs_commands,
        reaches_disk=disk is not None,
        repositories=not_listed if copies.has_repositories else None,
        folders=None if folders is None else not_listed,
    )


def folders_at(copies: Copies, folders: Path | None) -> ListFolders:
    """Return what lists the repositories and the folders of a worker."""

    def listed() -> tuple[Below | None, Below | None]:
        below = None if folders is None else names_below(folders)
        return copies.names_of_repositories(), below

    return listed


class Presence:
    """Sends the signs of a worker.

    ``sign`` holds what stays the same. ``list_folders`` returns the names of the
    repositories and of the folders, and is asked for each sign, since a person can add
    one. A sign goes out without them when the disk does not answer.
    """

    def __init__(
        self,
        sign: WorkerSign,
        list_folders: ListFolders,
        send: Callable[[WorkerSign], Awaitable[None]],
        *,
        interval: float = WORKER_SIGN_INTERVAL,
        disk_answers_within: float = _DISK_ANSWERS_WITHIN,
    ) -> None:
        self._sign = sign
        self._list_folders = list_folders
        self._send = send
        self._interval = interval
        self._disk_answers_within = disk_answers_within
        self._listing: asyncio.Task[tuple[Below | None, Below | None]] | None = None

    @asynccontextmanager
    async def shown(self) -> AsyncIterator[None]:
        """Send signs until the block ends, and one that says that it leaves."""
        sending = asyncio.create_task(self._send_signs())
        try:
            yield
        finally:
            sending.cancel()
            if self._listing is not None:
                self._listing.cancel()
            # What cancels this task itself meanwhile has to come through.
            await asyncio.gather(sending, return_exceptions=True)
            await self._send(self._sign.model_copy(update={"leaves": True}))

    async def _send_signs(self) -> None:
        while True:
            try:
                await self._send(await self._newest())
            except Exception as error:
                _log.warning("A sign was not sent: %s", type(error).__name__)
            await asyncio.sleep(self._interval)

    async def _newest(self) -> WorkerSign:
        # While the disk is slow, nobody asks it a second time.
        if self._listing is None:
            self._listing = asyncio.create_task(asyncio.to_thread(self._list_folders))
        await asyncio.wait({self._listing}, timeout=self._disk_answers_within)
        if not self._listing.done():
            return self._sign
        listing, self._listing = self._listing, None
        try:
            repositories, folders = listing.result()
        except OSError as error:
            _log.warning("The folders were not listed: %s", type(error).__name__)
            return self._sign
        names = {"repositories": repositories, "folders": folders}
        return self._sign.model_copy(update=names)
