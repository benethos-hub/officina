"""Say where an error happened, for a line of the log."""

from __future__ import annotations

from traceback import walk_tb


def place_of(error: Exception) -> str:
    """Name the module and the line of this project where an error came through last.

    Never its text, since that can hold data.
    """
    place = "no module of this project"
    for frame, line in walk_tb(error.__traceback__):
        module = frame.f_globals.get("__name__", "")
        if module.startswith("benethos_officina_"):
            place = f"{module}, line {line}"
    return place
