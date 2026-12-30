"""What goes wrong with a repository or a copy of it."""

from __future__ import annotations


class CopyError(Exception):
    """Something cannot be done with a copy. The text names no path."""
