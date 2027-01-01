"""What the memory refuses: the errors, and what no text of a point may hold."""

from __future__ import annotations

from collections.abc import Iterable

from benethos_officina_common.forms_of_secrets import secret_in
from benethos_officina_common.messaging.memory import PointKind, most_characters


class PointRefusedError(Exception):
    """Something cannot be done. The text says why, and nothing was changed."""


class UnknownPointError(Exception):
    """There is no point with this number."""


def refuse_long_text(kind: PointKind, text: str) -> None:
    if len(text) > most_characters(kind):
        what = "note" if kind == PointKind.NOTE else "point"
        raise PointRefusedError(
            f"A {what} has at most {most_characters(kind)} characters."
        )


def refuse_secrets(texts: Iterable[str]) -> None:
    """Refuse texts that seem to hold a secret. The answer does not repeat it."""
    for text in texts:
        if (found := secret_in(text)) is not None:
            raise PointRefusedError(
                f"The text seems to hold {found}. The memory keeps no secret. Say"
                " where it is kept instead."
            )
