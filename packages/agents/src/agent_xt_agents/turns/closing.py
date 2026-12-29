"""Close the working copy of an agent that ended without a worker."""

from __future__ import annotations

import asyncio
import logging

from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.errors import CopyError
from agent_xt_common.messaging.events import CopyKeptData
from agent_xt_common.messaging.turns import CloseCopy, CopyClosed
from agent_xt_common.texts import cut_name

# After so many attempts the work stays in its folder.
_ATTEMPTS = 3

_log = logging.getLogger(__name__)


async def close_copy(copies: Copies, task: CloseCopy, attempt: int) -> CopyClosed:
    """Store the work in a copy and remove the copy. To do it twice does no harm.

    Raise ``CopyError`` when the task is to come again. After the last attempt the
    copy stays where it is and holds back no other one.
    """
    copy, branch, kept = task.working_copy, None, None
    try:
        branch = await asyncio.to_thread(copies.store, task.run_id, copy)
        await asyncio.to_thread(copies.remove, copy)
    except CopyError as error:
        if attempt < _ATTEMPTS:
            raise
        kept = await asyncio.to_thread(copies.give_up, copy)
        _log.error("The copy of agent %s stays in %s. %s", copy.owner, kept, error)
    except OSError as error:
        name = type(error).__name__
        _log.warning("A folder of agent %s is left over. %s", copy.owner, name)
    return CopyClosed(
        task=task.id,
        owner=copy.owner,
        branch=branch,
        kept=None if kept is None else CopyKeptData(folder=cut_name(kept.name)),
    )
