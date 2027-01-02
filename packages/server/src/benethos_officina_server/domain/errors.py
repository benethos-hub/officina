"""The errors that several folders raise."""

from __future__ import annotations


class UnknownProjectError(Exception):
    """There is no project with this id."""


class AccessRefusedError(Exception):
    """A user cannot get access to a project or a chat. It says why."""
