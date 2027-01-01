"""The folder ``config`` of the repository, for tests that run with its types."""

from __future__ import annotations

from pathlib import Path
from typing import Final

CONFIG: Final = Path(__file__).resolve().parents[3] / "config"
