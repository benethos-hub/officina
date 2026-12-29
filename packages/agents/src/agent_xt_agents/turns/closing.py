"""Close the working copy of an agent that ended without a worker."""

from __future__ import annotations

import asyncio
import logging

from agent_xt_agents.copies.copies import Copies, CopyError
from agent_xt_common.messaging.events import BranchStoredData
from agent_xt_common.messaging.turns import CloseCopy

# After so many attempts the work stays in its folder.
_ATTEMPTS = 3

_log = logging.getLogger(__name__)


async def close_copy(
    copies: Copies, task: CloseCopy, attempt: int
) -> BranchStoredData | None:
    """Store the work in a copy and remove the copy. To do it twice does no harm.

    Raise ``CopyError`` when the task is to come again. After the last attempt the
    copy stays where it is and holds back no other one.
    """
    copy = task.working_copy
    try:
        branch = await asyncio.to_thread(copies.store, task.run_id, copy)
    except CopyError as error:
        if attempt < _ATTEMPTS:
            raise
        _log.error("The copy of agent %s stays in its folder. %s", copy.owner, error)
        await asyncio.to_thread(copies.let_go, copy)
        return None
    try:
        await asyncio.to_thread(copies.remove, copy)
    except OSError as error:
        name = type(error).__name__
        _log.warning("A folder of agent %s is left over. %s", copy.owner, name)
    return branch
