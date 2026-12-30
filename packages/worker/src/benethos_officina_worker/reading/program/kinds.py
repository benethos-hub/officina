"""Tells a picture by the first bytes of a file. The worker asks this too."""

from __future__ import annotations

from typing import Final

_PICTURES: Final = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a")


def is_picture(content: bytes) -> bool:
    """Say whether a file begins as a picture does. Its name can say something else."""
    return content.startswith(_PICTURES) or _is_webp(content)


def _is_webp(content: bytes) -> bool:
    return content.startswith(b"RIFF") and content[8:12] == b"WEBP"
