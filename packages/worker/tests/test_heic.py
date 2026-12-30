"""A photo in the format HEIC becomes a picture for a model.

The library for pictures writes no such photo. So one lies beside the tests, made by
``heif-enc`` of libheif with the encoder kvazaar. It has four colours. It lies on its
side, both by the file and by the notes of the camera.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from PIL import ExifTags, Image

from benethos_officina_worker.reading.program import heic
from benethos_officina_worker.reading.program.answers import Picture, Refused
from benethos_officina_worker.reading.program.kinds import is_picture
from benethos_officina_worker.reading.program.main import prepared
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.containers import Containers

PHOTO = Path(__file__).with_name("photo.heic").read_bytes()
RED, GREEN, BLUE, YELLOW = (255, 0, 0), (0, 128, 0), (0, 0, 255), (255, 255, 0)
PLACES = {(10, 10): RED, (50, 10): GREEN, (10, 30): BLUE, (50, 30): YELLOW}


def _head(*marks: bytes, size: int | None = None) -> bytes:
    """Return how a file of this family begins: a main mark, a number and more marks."""
    box = b"ftyp" + marks[0] + bytes(4) + b"".join(marks[1:])
    return (size or len(box) + 4).to_bytes(4) + box + b"\0\0\0\x20meta"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (PHOTO, True),
        (_head(b"heic", b"mif1", b"heic"), True),
        # Ten bits for a colour, as some cameras and newer phones store them.
        (_head(b"heix", b"mif1"), True),
        (_head(b"mif1", b"miaf", b"heic"), True),
        (_head(b"avif", b"mif1", b"miaf"), False),
        (_head(b"isom", b"iso2", b"avc1", b"mp41"), False),
        (_head(b"qt  "), False),
        # A mark counts in the first box alone.
        (_head(b"isom") + b"heic", False),
        (_head(b"heic")[:8], False),
        (b"heic", False),
        # A box that says it is larger than the file.
        (_head(b"isom", size=4_000_000_000) + bytes(1_000), False),
    ],
)
def test_a_photo_is_told_by_the_marks_at_its_beginning(
    content: bytes, expected: bool
) -> None:
    assert is_picture(content) is expected


def _converted(picture: Image.Image, **options: Any) -> bytes:
    written = BytesIO()
    picture.save(written, "PNG", **options)
    return written.getvalue()


def _ends(code: int, made: bytes = b"") -> Callable[..., Any]:
    """Return what takes the place of the program that converts a photo."""

    def run(words: tuple[str, ...], **_: Any) -> subprocess.CompletedProcess[bytes]:
        photo, picture = map(Path, words[-2:])
        assert photo.read_bytes() == PHOTO
        if made:
            picture.write_bytes(made)
        return subprocess.CompletedProcess(words, code)

    return run


def test_a_photo_stays_a_photo_without_its_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    notes = Image.Exif()
    notes[ExifTags.Base.Make] = "A camera of somebody"
    # The picture is upright. This mark was left over.
    notes[ExifTags.Base.Orientation] = 6
    made = _converted(Image.new("RGB", (4_032, 3_024), RED), exif=notes)
    monkeypatch.setattr(subprocess, "run", _ends(0, made))
    answer, data = prepared(PHOTO)
    assert answer == Picture("image/jpeg", (4_032, 3_024), (2_212, 1_659), turned=False)
    picture = Image.open(BytesIO(data))
    assert not picture.getexif()
    assert b"somebody" not in data


@pytest.mark.parametrize(
    ("code", "reason"), [(1, "broken"), (-9, "too_large"), (-11, "broken")]
)
def test_a_photo_that_is_not_converted_is_refused(
    code: int, reason: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "run", _ends(code, b"a part of a picture"))
    assert prepared(PHOTO) == (Refused(reason), b"")


def test_a_photo_with_too_many_points_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _converted(Image.new("1", (10_000, 10_001)))
    monkeypatch.setattr(subprocess, "run", _ends(0, made))
    assert prepared(PHOTO) == (Refused("too_large"), b"")


def test_without_the_program_a_photo_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(heic, "_PROGRAM", "a-program-that-nobody-has")
    assert prepared(PHOTO) == (Refused("library"), b"")


async def test_the_image_shows_a_photo_of_a_phone(image_for_commands: str) -> None:
    place = Containers(image_for_commands)
    code, _ = place.ask_about(b"", "sh", "-c", "command -v heif-thumbnailer")
    if code:
        pytest.skip("The image has no heif-thumbnailer. Build it again.")
    reader = Reader(place)
    answer, data = await reader.prepared(PHOTO)
    assert answer == Picture("image/jpeg", (60, 40), (60, 40), turned=False)
    picture = Image.open(BytesIO(data))
    for at, colour in PLACES.items():
        seen: Any = picture.getpixel(at)
        assert all(abs(a - b) < 20 for a, b in zip(seen, colour, strict=True)), at
    assert b"somebody" not in data
    half = PHOTO[: len(PHOTO) // 2]
    assert await reader.prepared(half) == (Refused("broken"), b"")
