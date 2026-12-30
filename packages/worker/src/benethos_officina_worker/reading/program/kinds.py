"""Tells a picture by the first bytes of a file. The worker asks this too."""

from __future__ import annotations

from typing import Final

_PICTURES: Final = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a")
# The marks of a photo in the format HEIC, with eight bits for a colour and with more.
_HEIC: Final = frozenset({b"heic", b"heix"})
# How far they are looked for. A file has a few of them right at its beginning.
_MARKS_END: Final = 200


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
