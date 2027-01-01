"""The error of a project that is not there, which several folders raise."""

from __future__ import annotations


class UnknownProjectError(Exception):
    """There is no project with this id."""
