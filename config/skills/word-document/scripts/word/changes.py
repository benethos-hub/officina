"""The values of a change, as the file in JSON has them."""

from __future__ import annotations

from typing import Any, Final

from word.markdown_blocks import CONTROL
from word.texts import CannotChangeError

# Signs of Markdown, which a plain text does not know.
_MARKDOWN: Final = ("**", "`", "](")

Change = dict[str, Any]


def text_of(change: Change, name: str) -> str:
    """Return a text. A number that stands there without quotes becomes one."""
    text = change[name]
    if isinstance(text, int) and not isinstance(text, bool):
        text = str(text)
    if isinstance(text, float):
        raise CannotChangeError(
            f"{text} stands without quotes. Write it as a text, just as it shall stand"
            " in the document."
        )
    if not isinstance(text, str):
        raise CannotChangeError(f'"{name}" is no text.')
    if CONTROL.search(text):
        raise CannotChangeError(f'"{name}" holds a sign that a document cannot hold.')
    return text.replace("\r\n", "\n")


def number_of(change: Change, name: str) -> int:
    number = change[name]
    if isinstance(number, str) and number.isdigit():
        number = int(number)
    if not isinstance(number, int) or isinstance(number, bool):
        raise CannotChangeError(f'"{name}" is no number.')
    return number


def flag_of(change: Change, name: str) -> bool:
    flag = change.get(name, False)
    if not isinstance(flag, bool):
        raise CannotChangeError(f'"{name}" is true or false.')
    return flag


def range_of(change: Change) -> tuple[Any, Any]:
    """Return the first and the last one of what is removed."""
    what = change["remove"]
    if not isinstance(what, list):
        return what, what
    if len(what) != 2:
        raise CannotChangeError('"remove" takes one place, or the first and the last.')
    return what[0], what[1]


def rows_of(rows: Any) -> list[list[str]]:
    is_list = isinstance(rows, list) and rows and all(isinstance(r, list) for r in rows)
    if not is_list:
        raise CannotChangeError(
            '"add" is a list of rows, and each row a list of texts.'
        )
    return [[text_of({"add": one}, "add") for one in row] for row in rows]


def refuse_markdown(new: str, old: str) -> None:
    for sign in _MARKDOWN:
        if sign in new and sign not in old:
            raise CannotChangeError(
                f"The new text is plain, so {sign} would stand in the document. It gets"
                ' the format of its place. Only "add" takes Markdown.'
            )
    if "\n\n" in new:
        raise CannotChangeError('A new paragraph is made with "add".')
