"""Where an agent works during a turn, and what it leaves there."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.tools.calls import Tree
from agent_xt_agents.tools.surroundings import Commands, Surroundings
from agent_xt_common.messaging.events import BranchStoredData
from agent_xt_common.messaging.turns import WorkingCopy

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CopyOfAgent:
    """The working copy in which an agent works."""

    copies: Copies
    run_id: UUID
    copy: WorkingCopy
    # Whether it was made for this agent, and not for one above it.
    own: bool
    # Whether the agent did nothing yet.
    new: bool


class Workplace:
    """What an agent only reads, or its working copy.

    ``directory`` returns the folder for an agent without a copy.
    """

    def __init__(
        self,
        directory: Callable[[], Path],
        tree: Tree,
        copy: CopyOfAgent | None = None,
        commands: Commands | None = None,
    ) -> None:
        self._directory = directory
        self._tree = tree
        self._copy = copy
        self._commands = commands

    async def open(self) -> Surroundings:
        """Return what the tools of the agent work on, or raise ``CopyError``."""
        one = self._copy
        if one is None:
            return Surroundings(await asyncio.to_thread(self._directory), self._tree)
        # A clone of a large repository takes a while.
        folder = await asyncio.to_thread(
            one.copies.open, one.run_id, one.copy, new=one.own and one.new
        )
        return Surroundings(
            folder, self._tree, may_change=True, commands=self._commands
        )

    async def store_work(self) -> BranchStoredData | None:
        """Store what an agent did in a copy of its own, once it has finished.

        Return ``None`` when there is nothing to store. When it fails the copy
        stays, and the agent finishes all the same.
        """
        one = self._copy
        if one is None or not one.own:
            return None
        try:
            return await asyncio.to_thread(one.copies.store, one.run_id, one.copy)
        except CopyError as error:
            _log.warning("The copy of agent %s stays. %s", one.copy.owner, error)
            self._copy = None
            return None

    async def leave(self) -> None:
        """Remove a copy of its own whose work is stored and reported."""
        one = self._copy
        if one is None or not one.own:
            return
        try:
            await asyncio.to_thread(one.copies.remove, one.copy)
        except (CopyError, OSError) as error:
            name = type(error).__name__
            _log.warning("The copy of agent %s stays. %s", one.copy.owner, name)
