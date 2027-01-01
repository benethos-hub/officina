"""Pack the repository of a project and hand it to the server. No model is asked."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from collections.abc import Awaitable, Callable
from typing import IO, Final

from benethos_officina_common.messaging.files import FILE_PART, parts_of
from benethos_officina_common.messaging.packs import (
    MAX_LEFT_OUT,
    BeginPack,
    PackFailed,
    SavePackPart,
    TellStates,
    WhyNoPack,
)
from benethos_officina_common.messaging.turns import PackRepository
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import GitError, OnMachine
from benethos_officina_worker.copies.packing import Packed, TooLargeError, pack
from benethos_officina_worker.copies.repositories import (
    NeverFetchedError,
    NoStartError,
    NoSuchStateError,
    Start,
)

# After so many attempts the person hears why there is no pack.
_ATTEMPTS: Final = 3

_log = logging.getLogger(__name__)

# Tells the server how far the pack is. The answer is whether it is still wanted.
Tell = Callable[[BeginPack | TellStates | SavePackPart | PackFailed], Awaitable[bool]]


async def pack_repository(
    copies: Copies, task: PackRepository, attempt: int, tell: Tell
) -> bool:
    """Pack what the task names, or else what a new thread would start from.

    Return whether the task is done. Otherwise it is to come again, since another worker
    can have the repository.
    """
    if not await tell(BeginPack(pack=task.id, attempt=attempt)):
        return True
    # The file has no name on most machines, and it is gone with the block.
    with tempfile.TemporaryFile() as file:
        try:
            # A person can choose anew by them, also when this pack fails.
            states = await asyncio.to_thread(copies.states, task.source)
            told = TellStates(pack=task.id, attempt=attempt, states=states)
            if not await tell(told):
                return True
            start, packed = await asyncio.to_thread(_pack, copies, task, file)
        except TooLargeError:
            # No other worker makes it smaller.
            failed = PackFailed(pack=task.id, attempt=attempt, reason="too_large")
            await tell(failed)
            return True
        except (CopyError, GitError, OSError) as error:
            if attempt < _ATTEMPTS:
                _log.warning("A repository is not packed yet: %s", _name(error))
                return False
            _log.error("A repository was not packed: %s", _name(error))
            reason = _reason(error)
            await tell(PackFailed(pack=task.id, attempt=attempt, reason=reason))
            return True
        await _send(file, task, attempt, start, packed, tell)
    return True


def _pack(
    copies: Copies, task: PackRepository, file: IO[bytes]
) -> tuple[Start, Packed]:
    if task.wanted is None:
        folder, start = copies.known_start(task.source)
    else:
        folder, start = copies.chosen(task.source, task.wanted)
    return start, pack(OnMachine(folder), start.commit, file, task.most_bytes)


async def _send(
    file: IO[bytes],
    task: PackRepository,
    attempt: int,
    start: Start,
    packed: Packed,
    tell: Tell,
) -> None:
    file.seek(0)
    for number in range(1, parts_of(packed.size) + 1):
        part = SavePackPart(
            pack=task.id,
            attempt=attempt,
            commit=start.commit,
            branch=start.branch,
            committed_at=packed.committed_at,
            left_out=packed.left_out[:MAX_LEFT_OUT],
            more_left_out=max(len(packed.left_out) - MAX_LEFT_OUT, 0),
            size=packed.size,
            number=number,
            content=await asyncio.to_thread(file.read, FILE_PART),
        )
        if not await tell(part):
            _log.info("Nobody waits for the pack of a repository any more.")
            return


def _reason(error: Exception) -> WhyNoPack:
    if isinstance(error, NeverFetchedError):
        return "never_fetched"
    if isinstance(error, NoSuchStateError):
        return "no_such_state"
    if isinstance(error, NoStartError):
        return "no_commit"
    return "no_repository" if isinstance(error, CopyError) else "broken"


def _name(error: Exception) -> str:
    """Return what the log says. The text of another error can hold a path."""
    return str(error) if isinstance(error, CopyError) else type(error).__name__
