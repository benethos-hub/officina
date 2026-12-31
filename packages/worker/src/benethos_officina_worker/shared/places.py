"""Say where in this project an error came up, for the log."""

from __future__ import annotations

from traceback import walk_tb


def kind_and_place(error: Exception) -> str:
    """Name the class of an error and where in this project it came through last.

    Never its text, since that can hold data.
    """
    place = "no module of this project"
    for frame, line in walk_tb(error.__traceback__):
        module = frame.f_globals.get("__name__", "")
        if module.startswith("benethos_officina_"):
            place = f"{module}, line {line}"
    return f"{type(error).__name__} in {place}"
