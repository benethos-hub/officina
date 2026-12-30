"""Tell a text from other files, in whatever encoding it is."""

from __future__ import annotations

import codecs
import re
from contextlib import suppress
from typing import Final

from benethos_officina_common.messaging.files import kind_of

UTF_8: Final = "UTF-8"
# A text in UTF-16 mostly begins with one of them.
_MARKS: Final = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
# No text holds one of these characters. A tab and the ends of lines are none of them.
_CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def decoded(content: bytes, name: str) -> tuple[str, str] | None:
    """Return a text and its encoding, or ``None`` when the file is no text.

    A file does not say that it is in Windows-1252, and almost any file could be. So its
    name has to say that it is a text. An office program on Windows can write a table
    as such a text.
    """
    with suppress(UnicodeDecodeError):
        return content.decode(), UTF_8
    encoding = "Windows-1252"
    if content.startswith(_MARKS):
        encoding = "UTF-16"
    elif not kind_of(name).startswith("text/"):
        return None
    with suppress(UnicodeDecodeError):
        text = content.decode(encoding)
        if not _CONTROL.search(text):
            return text, encoding
    return None
