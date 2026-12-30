"""For whom a request to a model is made."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Marks:
    """The ids that a request through the gateway carries, and nothing else."""

    run: UUID
    agent: UUID
    # A run without a project has none.
    project: UUID | None
