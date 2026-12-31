"""How it went when an agent loaded a skill, as it is stored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, kw_only=True)
class SkillLoad:
    """How it went when an agent loaded a skill."""

    time: datetime
    run_id: UUID
    agent_id: UUID
    # Whether the agent got the instructions.
    loaded: bool
    # Whether somebody looked for what the skill needs, and what was not there.
    looked: bool
    programs: tuple[str, ...]
    python_packages: tuple[str, ...]
