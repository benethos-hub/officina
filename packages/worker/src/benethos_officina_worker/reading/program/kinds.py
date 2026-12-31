"""Tells files apart by their first bytes. The worker asks this too."""

from __future__ import annotations

from typing import Final

_PICTURES: Final = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a")
# The marks of a photo in the format HEIC, with eight bits for a colour and with more.
_HEIC: Final = frozenset({b"heic", b"heix"})
# How far they are looked for. A file has a few of them right at its beginning.
_MARKS_END: Final = 200
# A newer document of Office is an archive of several files.
ARCHIVE: Final = b"PK\x03\x04"
# An older one, and the shell around a newer one with a password.
OLDER: Final = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def is_pdf(content: bytes) -> bool:
    """Say whether a file is a PDF. Something else can stand before its beginning."""
    return b"%PDF-" in content[:1024]


def can_be_document(content: bytes) -> bool:
    """Say whether it is worth to look into a file for the text of a document."""
    return content.startswith((ARCHIVE, OLDER)) or is_pdf(content)


def is_picture(content: bytes) -> bool:
    """Say whether a file begins as a picture does. Its name can say something else."""
    return content.startswith(_PICTURES) or _is_webp(content) or is_heic(content)


def is_heic(content: bytes) -> bool:
    """Say whether a file is a photo in the format HEIC.

    A film and pictures of other kinds begin in the same way, with other marks.
    """
    if content[4:8] != b"ftyp":
        return False
    marks = content[8 : min(int.from_bytes(content[:4]), _MARKS_END)]
    return any(marks[at : at + 4] in _HEIC for at in range(0, len(marks), 4))


def _is_webp(content: bytes) -> bool:
    return content.startswith(b"RIFF") and content[8:12] == b"WEBP"
