"""How this system names itself to those it asks."""

from __future__ import annotations

from importlib.metadata import version

CALLER = f"officina/{version('benethos-officina-worker')}"
