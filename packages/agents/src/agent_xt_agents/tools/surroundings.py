"""What the tools of an agent work on."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic_ai import RunContext

from agent_xt_agents.tools.calls import Tree


@dataclass(frozen=True)
class Surroundings:
    directory: Path
    tree: Tree
    # Whether the directory is a working copy. Otherwise it is only read.
    may_change: bool = False


Context = RunContext[Surroundings]
