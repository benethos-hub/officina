"""A picture is made ready for a model by the program that runs in a container.

These tests call its functions. The pictures are made here.
"""

from __future__ import annotations

import random
from io import BytesIO
from typing import Any

import pytest
from PIL import ExifTags, Image, PngImagePlugin

from benethos_officina_worker.reading.program.answers import Picture, Refused
from benethos_officina_worker.reading.program.main import prepared

RED, GREEN, BLUE, YELLOW = (255, 0, 0), (0, 128, 0), (0, 0, 255), (255, 255, 0)
# Which corner of the scene a camera stores at the top left, at the top right, at the
# bottom left and at the bottom right, for each of its marks.
CORNERS = {
    1: "ABCD",
    2: "BADC",
    3: "DCBA",
    4: "CDAB",
    5: "ACBD",
    6: "BDAC",
    7: "DBCA",
    8: "CADB",
}
SCENE = dict(zip("ABCD", (RED, GREEN, BLUE, YELLOW), strict=True))


def _file(picture: Image.Image, kind: str, **options: Any) -> bytes:
    written = BytesIO()
    picture.save(written, kind, **options)
    return written.getvalue()


def _four_colours(corners: str, width: int, height: int) -> Image.Image:
    small = Image.new("RGB", (2, 2))
    small.putdata([SCENE[corner] for corner in corners])
    return small.resize((width, height), Image.Resampling.NEAREST)


def _noise(mode: str, width: int, height: int) -> Image.Image:
    """Return a picture that no file can hold in little room."""
    count = width * height * len(mode)
    return Image.frombytes(mode, (width, height), random.Random(1).randbytes(count))


def _opened(content: bytes) -> tuple[Picture, Image.Image]:
    answer, data = prepared(content)
    assert isinstance(answer, Picture), answer
    picture = Image.open(BytesIO(data))
    picture.load()
    assert picture.get_format_mimetype() == answer.kind
    assert picture.size == answer.shown
    return answer, picture


def _is(found: Any, wanted: tuple[int, ...]) -> bool:
    """Compare two colours. A JPEG changes them a little."""
    return all(abs(one - other) < 12 for one, other in zip(found, wanted, strict=True))


@pytest.mark.parametrize("mark", CORNERS)
def test_a_photo_is_turned_upright(mark: int) -> None:
    size = (60, 40) if mark < 5 else (40, 60)
    notes = Image.Exif()
    notes[ExifTags.Base.Orientation] = mark
    answer, picture = _opened(
        _file(_four_colours(CORNERS[mark], *size), "JPEG", exif=notes, quality=95)
    )
    assert answer == Picture("image/jpeg", (60, 40), (60, 40), turned=mark > 1)
    places = {"A": (10, 10), "B": (50, 10), "C": (10, 30), "D": (50, 30)}
    for corner, place in places.items():
        assert _is(picture.getpixel(place), SCENE[corner]), corner


def test_a_photo_that_is_too_large_becomes_smaller() -> None:
    notes = Image.Exif()
    notes[ExifTags.Base.Orientation] = 6
    photo = _file(_four_colours("BDAC", 8_165, 6_124), "JPEG", exif=notes)
    answer, picture = _opened(photo)
    # The sizes are those that a person sees.
    assert answer == Picture("image/jpeg", (6_124, 8_165), (1_659, 2_212), turned=True)
    assert _is(picture.getpixel((100, 100)), RED)
    assert _is(picture.getpixel((1_600, 2_200)), YELLOW)


@pytest.mark.parametrize(
    ("original", "shown"),
    [
        ((1_920, 1_080), (1_920, 1_080)),
        ((1_932, 1_932), (1_932, 1_932)),
        # Here the fields of 28 by 28 pixels are too many.
        ((1_933, 1_933), (1_932, 1_932)),
        ((4_032, 3_024), (2_212, 1_659)),
        ((3_024, 4_032), (1_659, 2_212)),
        # Here a side is too long.
        ((3_840, 2_160), (2_576, 1_449)),
        ((1_290, 2_796), (1_188, 2_576)),
        ((9_000, 1), (2_576, 1)),
        # One field more than the limit.
        ((2_436, 1_540), (2_408, 1_522)),
    ],
)
def test_a_picture_gets_the_largest_size_that_a_model_leaves(
    original: tuple[int, int], shown: tuple[int, int]
) -> None:
    answer, _ = _opened(_file(Image.new("L", original), "PNG"))
    assert (answer.original, answer.shown) == (original, shown)


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_nothing_of_what_a_camera_noted_goes_along(kind: str) -> None:
    notes = Image.Exif()
    notes[ExifTags.Base.Make] = "A camera of somebody"
    notes[ExifTags.Base.DateTime] = "2026:12:30 10:11:12"
    place = notes.get_ifd(ExifTags.IFD.GPSInfo)
    place[ExifTags.GPS.GPSLatitudeRef] = "N"
    place[ExifTags.GPS.GPSLatitude] = (12.0, 34.0, 56.0)
    texts = PngImagePlugin.PngInfo()
    texts.add_text("Author", "Somebody")
    more = {
        "JPEG": {"comment": b"Somebody", "xmp": b"<x>Somebody</x>"},
        "PNG": {"pnginfo": texts},
        "WEBP": {"xmp": b"<x>Somebody</x>", "lossless": True},
    }[kind]
    content = _file(
        Image.new("RGB", (30, 20), RED), kind, exif=notes, icc_profile=b"abc", **more
    )
    given = Image.open(BytesIO(content))
    assert given.getexif().get_ifd(ExifTags.IFD.GPSInfo)
    for word in (b"somebody", b"2026:12:30"):
        assert word in content.lower()
    _, data = prepared(content)
    made = Image.open(BytesIO(data))
    made.load()
    assert set(made.info) <= {"jfif", "jfif_version", "jfif_unit", "jfif_density"}
    assert not made.getexif()
    for word in (b"somebody", b"2026:12:30", b"exif", b"xmp", b"gps"):
        assert word not in data.lower()


def test_a_drawing_stays_as_it_is_with_what_shows_through() -> None:
    drawing = Image.new("RGBA", (30, 20), (*RED, 255))
    drawing.putpixel((3, 4), (0, 0, 255, 0))
    answer, picture = _opened(_file(drawing, "PNG"))
    assert answer == Picture("image/png", (30, 20), (30, 20), turned=False)
    assert picture.getpixel((0, 0)) == (*RED, 255)
    pixel = picture.getpixel((3, 4))
    assert isinstance(pixel, tuple)
    assert pixel[3] == 0


def test_a_drawing_that_would_be_too_large_becomes_a_photo_on_white() -> None:
    drawing = _noise("RGBA", 1_100, 900)
    drawing.paste((0, 0, 0, 0), (0, 0, 200, 200))
    content = _file(drawing, "PNG")
    assert len(content) > 3_000_000
    answer, data = prepared(content)
    assert answer == Picture("image/jpeg", (1_100, 900), (1_100, 900), turned=False)
    assert len(data) <= 3_000_000
    assert _is(Image.open(BytesIO(data)).getpixel((90, 90)), (255, 255, 255))


def test_even_the_worst_photo_is_small_enough() -> None:
    noise = _noise("RGB", 1_932, 1_932)
    answer, data = prepared(_file(noise, "JPEG", quality=95))
    assert answer == Picture("image/jpeg", (1_932, 1_932), (1_932, 1_932), turned=False)
    assert len(data) <= 3_000_000


def test_of_a_moving_picture_the_first_one_is_shown() -> None:
    first, second = (Image.new("RGB", (30, 20), colour) for colour in (RED, BLUE))
    content = _file(first, "GIF", save_all=True, append_images=[second])
    answer, picture = _opened(content)
    assert answer == Picture("image/png", (30, 20), (30, 20), turned=False)
    assert picture.convert("RGB").getpixel((5, 5)) == RED


@pytest.mark.parametrize(
    ("mode", "kind", "colour", "seen"),
    [
        ("1", "PNG", 1, (255, 255, 255)),
        ("L", "PNG", 100, (100, 100, 100)),
        ("LA", "PNG", (100, 255), (100, 100, 100)),
        ("P", "PNG", 5, None),
        ("I;16", "PNG", 200 * 256, (200, 200, 200)),
        ("RGB", "WEBP", RED, RED),
        ("CMYK", "JPEG", (0, 255, 255, 0), RED),
    ],
)
def test_the_colours_of_every_kind_of_picture_are_right(
    mode: str, kind: str, colour: Any, seen: tuple[int, ...] | None
) -> None:
    given = Image.new(mode, (30, 20), colour)
    if mode == "P":
        given.putpalette([value for value in range(256) for _ in range(3)])
        seen = (5, 5, 5)
    assert seen is not None
    _, picture = _opened(_file(given, kind))
    assert _is(picture.convert("RGB").getpixel((5, 5)), seen)


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "GIF", "WEBP"])
def test_a_picture_that_ends_in_the_middle_is_refused(kind: str) -> None:
    content = _file(_noise("RGB", 300, 200), kind)
    assert prepared(content[: len(content) // 2]) == (Refused("broken"), b"")


def test_a_picture_with_too_many_points_is_not_opened() -> None:
    small, large = (
        _file(Image.new("1", (10_000, height)), "PNG") for height in (10_000, 10_001)
    )
    assert isinstance(prepared(small)[0], Picture)
    assert prepared(large) == (Refused("too_large"), b"")


@pytest.mark.parametrize("kind", ["JPEG", "PNG"])
def test_the_same_file_gives_the_same_bytes(kind: str) -> None:
    content = _file(_noise("RGB", 2_600, 300), kind)
    assert prepared(content) == prepared(content)
