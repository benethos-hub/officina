"""The settings for all projects, as they are stored."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from benethos_officina_server.shared.users import Named


@dataclass(frozen=True, kw_only=True)
class SettingsForAll:
    """What a person sets for all projects."""

    writing_rules: str = ""
    answer_language: str = ""
    # The values with which the form of a new project begins, by their names. One that
    # is missing was never set.
    new_project: Mapping[str, Any] = field(default_factory=dict)
    # Who changed them last, and when. Missing before somebody did.
    by_user: Named | None = None
    changed_at: datetime | None = None
