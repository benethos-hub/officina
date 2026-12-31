"""The names of users and of what belongs to them."""

from __future__ import annotations

import unicodedata

MAX_NAME = 60


class NameRefusedError(Exception):
    """A name cannot be taken. The text says why to a person."""


def checked_name(name: str, whose: str) -> str:
    """Return a name as it is stored, or raise ``NameRefusedError``.

    ``whose`` says in the text of the error what gets the name, such as "a user".
    """
    name = unicodedata.normalize("NFC", name.strip())
    if not name:
        raise NameRefusedError(f"{whose.capitalize()} needs a name.")
    if len(name) > MAX_NAME:
        raise NameRefusedError(
            f"The name of {whose} has at most {MAX_NAME} characters."
        )
    # That covers a line break and every character that nobody sees.
    if not name.isprintable():
        raise NameRefusedError(
            f"The name of {whose} holds a character that is not shown."
        )
    return name


def name_key(name: str) -> str:
    """Return the form of a name that is compared.

    Upper and lower case make no second name, and neither does another way to store the
    same letter or a space around it.
    """
    folded = unicodedata.normalize("NFKC", name.strip()).casefold()
    return unicodedata.normalize("NFKC", folded)
