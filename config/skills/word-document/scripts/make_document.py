"""Make a Word document from a text in Markdown."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from word.markdown_blocks import CONTROL, CannotMakeError, Maker
from word.new_document import new_document

# A language alone does not say which spelling Word checks.
LANGUAGES = {"en": "en-US", "da": "da-DK", "sv": "sv-SE", "cs": "cs-CZ", "el": "el-GR"}


def _full_language(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", name):
        raise CannotMakeError(f"{name} is no language. Write it as de or as en-GB.")
    first, _, rest = name.partition("-")
    first = first.lower()
    if rest:
        return f"{first}-{rest}"
    return LANGUAGES.get(first, f"{first}-{first.upper()}")


def make_document(source: Path, target: Path, title: str | None, language: str) -> str:
    """Make the document and return what it holds."""
    if target.suffix.lower() != ".docx":
        raise CannotMakeError(
            f"The name of the document does not end in .docx: {target}"
        )
    if not source.is_file():
        raise CannotMakeError(f"There is no file {source}.")
    try:
        text = source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise CannotMakeError(f"{source} is no text in UTF-8.") from None
    clean = None if title is None else CONTROL.sub("\ufffd", title)
    document = new_document(clean, _full_language(language))
    maker = Maker(document, text, source.parent)
    maker.make()
    try:
        document.save(str(target))
    except OSError as error:
        why = error.strerror or type(error).__name__
        raise CannotMakeError(f"{target} cannot be written: {why}.") from None
    return "\n".join([f"Made {target}", *maker.outline.lines()])


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make a Word document from Markdown.")
    parser.add_argument("source", type=Path, help="the text in Markdown")
    parser.add_argument("target", type=Path, help="the document, which ends in .docx")
    parser.add_argument("--title", help="stands above the text and in the properties")
    parser.add_argument("--language", default="en", help="for the spelling, such as de")
    given = parser.parse_args(arguments)
    try:
        print(make_document(given.source, given.target, given.title, given.language))
    except CannotMakeError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
