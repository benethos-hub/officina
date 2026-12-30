"""Open a photo in the format HEIC, in which many phones store theirs."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from PIL import Image

from benethos_officina_worker.reading.program.answers import RefusedError

# It comes with the library libheif. The library for pictures reads no such photo.
_PROGRAM: Final = "heif-thumbnailer"
# No photo has a longer side. The program would make it smaller, and in a rough way.
_LONGEST_SIDE: Final = 100_000
# The code of a program that was ended because the memory was full.
_ENDED: Final = -9


@contextmanager
def opened(content: bytes) -> Iterator[Image.Image]:
    """Return a photo in its whole size. It is upright, as the file says it."""
    with TemporaryDirectory() as folder:
        photo, picture = Path(folder, "photo"), Path(folder, "picture")
        photo.write_bytes(content)
        _convert(photo, picture)
        with Image.open(picture, formats=("PNG",)) as one:
            yield one


def _convert(photo: Path, picture: Path) -> None:
    # Without "-p" it takes the small preview that a phone puts into the file.
    words = (_PROGRAM, "-p", "-s", str(_LONGEST_SIDE), str(photo), str(picture))
    quiet = subprocess.DEVNULL
    try:
        code = subprocess.run(words, stdout=quiet, stderr=quiet, check=False).returncode
    except FileNotFoundError:
        raise RefusedError("library") from None
    if code:
        raise RefusedError("too_large" if code == _ENDED else "broken")
