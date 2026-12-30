"""The error for what cannot be done with a point."""

from __future__ import annotations


class PointRefusedError(Exception):
    """Something cannot be done. The text says why, and nothing was changed."""


class UnknownProjectError(Exception):
    """There is no project with this id."""
