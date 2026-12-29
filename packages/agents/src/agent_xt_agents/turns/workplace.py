"""Where an agent works during a turn."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

from agent_xt_agents.tools.calls import Tree
from agent_xt_agents.tools.surroundings import Surroundings


class Workplace:
    """The working directory of the worker, or the working copy of an agent.

    ``open_copy`` returns the folder of the copy. It can take a while and raise
    an error with a reason. An agent without a copy has none.
    """

    def __init__(
        self, directory: Path, tree: Tree, open_copy: Callable[[], Path] | None = None
    ) -> None:
        self._directory = directory
        self._tree = tree
        self._open_copy = open_copy

    async def open(self) -> Surroundings:
        """Return what the tools of the agent work on."""
        if self._open_copy is None:
            return Surroundings(self._directory, self._tree)
        folder = await asyncio.to_thread(self._open_copy)
        return Surroundings(folder, self._tree, may_change=True)
