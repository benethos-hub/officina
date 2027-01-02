"""Do what is left when an agent or a thread is at its end. No model is asked."""

from __future__ import annotations

import asyncio
import logging

from benethos_officina_common.messaging.event_data import BranchLeftData, CopyKeptData
from benethos_officina_common.messaging.turns import (
    BringIn,
    BroughtIn,
    CloseCopy,
    CopyClosed,
    Workplace,
)
from benethos_officina_common.texts import cut_name, cut_names
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.shared.places import kind_and_place

# After so many attempts the work stays in its folder.
_ATTEMPTS = 3

_log = logging.getLogger(__name__)


async def close_copy(copies: Copies, task: CloseCopy, attempt: int) -> CopyClosed:
    """Store the work in a workplace and remove it. To do it twice does no harm.

    Raise what went wrong when the task is to come again. After the last attempt the
    workplace stays where it is and holds back no other one. The agent above and the
    next run of the thread wait for this task, so it ends whatever goes wrong. Only a
    worker that has no folder for workplaces leaves it to another one. Let the copy go
    once the server knows the answer. Until then a further attempt gives the same one.
    """
    workplace, branch, kept = task.workplace, None, None
    left: tuple[BranchLeftData, ...] = ()
    try:
        branch = await asyncio.to_thread(copies.store, task.run_id, workplace)
        left = await asyncio.to_thread(copies.store_from_below, task.run_id, workplace)
        await _remove(copies, workplace)
    except Exception as error:
        if attempt < _ATTEMPTS:
            raise
        # Some can have gone along before one failed.
        left = await asyncio.to_thread(copies.taken_along, workplace)
        kept = await asyncio.to_thread(copies.give_up, workplace)
        why = _told_of(error)
        if kept is None:
            _log.error("The copy of agent %s was not closed. %s", workplace.owner, why)
        else:
            _log.error(
                "The copy of agent %s stays in %s. %s", workplace.owner, kept, why
            )
            _log.error("Do not run Git in there. The README of the worker says why.")
    return CopyClosed(
        task=task.id,
        owner=workplace.owner,
        branch=branch,
        kept=None if kept is None else CopyKeptData(folder=cut_name(kept.name)),
        left=left,
    )


async def let_go(copies: Copies, workplace: Workplace) -> None:
    """Forget a copy once the server knows what became of it.

    Do nothing when its workplace is there again. A worker that missed the end of the
    owner has then made it meanwhile. A task of its own closes that one and needs what
    is written down of it.
    """
    if not copies.parts_of(workplace).folder.is_dir():
        await asyncio.to_thread(copies.let_go, workplace)


def _told_of(error: Exception) -> str:
    """Return what the log says of an error. Only an own one is sure to hold no data."""
    return str(error) if isinstance(error, CopyError) else kind_and_place(error)


async def _remove(copies: Copies, workplace: Workplace) -> None:
    """Remove a workplace whose work is stored. A folder that stays does no harm."""
    try:
        await asyncio.to_thread(copies.remove, workplace, reported=False)
    except OSError as error:
        name = type(error).__name__
        _log.warning("A folder of agent %s is left over. %s", workplace.owner, name)


async def bring_result_in(copies: Copies, task: BringIn, attempt: int) -> BroughtIn:
    """Bring a confirmed result into the branch that threads start from.

    Raise what went wrong when the task is to come again. The later results of the
    project wait for this one, so it ends whatever goes wrong.
    """
    try:
        brought = await asyncio.to_thread(copies.bring_in, task)
    except Exception as error:
        if attempt < _ATTEMPTS:
            raise
        why = _told_of(error)
        _log.error("A result of run %s was not brought in. %s", task.run_id, why)
        return BroughtIn(
            task=task.id, state="failed", branch=None, start=None, files=(), more=False
        )
    files, more = cut_names(brought.files)
    return BroughtIn(
        task=task.id,
        state=brought.state,
        branch=brought.branch,
        start=brought.start,
        files=files,
        more=more,
    )
