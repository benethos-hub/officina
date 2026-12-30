"""Make a picture ready for a model: whole, upright, not too large and without notes."""

from __future__ import annotations

from contextlib import AbstractContextManager
from io import BytesIO
from math import ceil
from typing import Final, Literal

from PIL import ExifTags, Image

from benethos_officina_worker.reading.program import heic
from benethos_officina_worker.reading.program.answers import Picture, RefusedError
from benethos_officina_worker.reading.program.kinds import is_heic

# A model makes a picture smaller that has a longer side or more fields. These are the
# limits of the Claude models from 4.7 on. The older ones have lower limits. See
# https://platform.claude.com/docs/en/build-with-claude/vision-coordinates
LONGEST_SIDE: Final = 2_576
MOST_FIELDS: Final = 4_784
# How many pixels a side of a field has. A field that is not full counts as well.
_FIELD: Final = 28
# The provider takes 10 megabytes as base64, which is a third longer.
MOST_BYTES: Final = 3_000_000
MOST_PIXELS: Final = 100_000_000
# The first word is a photo. A phone can put several into one file.
_KINDS: Final = ("JPEG", "PNG", "GIF", "WEBP")
_PHOTOS: Final = frozenset({"JPEG", "MPO"})
# What brings a picture upright, by the mark of the camera.
_TURNS: Final = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}
# From this mark on the picture lies on its side.
_ON_ITS_SIDE: Final = 5
# With the last one even a picture that is nothing but noise is small enough.
_QUALITIES: Final = (90, 80, 65, 50, 30)

# The limit above holds. The library would only warn at first.
Image.MAX_IMAGE_PIXELS = None


def prepared(content: bytes) -> tuple[Picture, bytes]:
    """Return a picture as a model gets it, or raise what the library raises."""
    in_heic = is_heic(content)
    with _opened(content, in_heic=in_heic) as opened:
        width, height = opened.size
        # Nothing but the head of the picture was read so far.
        if width * height > MOST_PIXELS:
            raise RefusedError("too_large")
        # A photo in HEIC is upright by now, whatever its notes say.
        mark = 1 if in_heic else _mark_of(opened)
        is_photo = in_heic or opened.format in _PHOTOS
        picture = _smaller(opened)
    if mark in _TURNS:
        picture = picture.transpose(_TURNS[mark])
    if mark >= _ON_ITS_SIDE:
        width, height = height, width
    # What the file noted beside the picture stays behind, such as a comment.
    picture.info = {}
    kind, data = _written(picture, as_photo=is_photo)
    return Picture(kind, (width, height), picture.size, mark in _TURNS), data


def _opened(content: bytes, *, in_heic: bool) -> AbstractContextManager[Image.Image]:
    if in_heic:
        return heic.opened(content)
    return Image.open(BytesIO(content), formats=_KINDS)


def _mark_of(picture: Image.Image) -> int:
    """Return how the picture lies, as the camera says. With 1 it is upright."""
    try:
        return int(picture.getexif().get(ExifTags.Base.Orientation, 1))
    except Exception:
        # The notes can be broken while the picture is not.
        return 1


def _smaller(picture: Image.Image) -> Image.Image:
    """Return the whole picture in plain colours, in a size that a model leaves."""
    size = _fitting(*picture.size)
    if size == picture.size:
        return _plain(picture)
    return _plain(picture).resize(size, Image.Resampling.LANCZOS)


def _fitting(width: int, height: int) -> tuple[int, int]:
    """Return the largest size of the same shape that keeps both limits.

    The provider finds the size in the same way. So the model gets every point.
    """
    long = max(width, height)
    shape = long / min(width, height)

    def other(side: int) -> int:
        return max(1, round(side / shape))

    def fits(side: int) -> bool:
        fields = ceil(side / _FIELD) * ceil(other(side) / _FIELD)
        return side <= LONGEST_SIDE and fields <= MOST_FIELDS

    if fits(long):
        return width, height
    # The first one fits, and the last one does not.
    fitting, too_long = 1, long
    while fitting + 1 < too_long:
        middle = (fitting + too_long) // 2
        if fits(middle):
            fitting = middle
        else:
            too_long = middle
    if width > height:
        return fitting, other(fitting)
    return other(fitting), fitting


def _plain(picture: Image.Image) -> Image.Image:
    """Return the picture with eight bits for each colour of a point."""
    picture.load()
    if picture.mode.startswith("I"):
        # The library would cut off all that is brighter than the darkest greys.
        return picture.point(lambda value: value / 256).convert("L")
    mode = "L" if picture.mode in {"1", "L"} else "RGB"
    if picture.has_transparency_data:
        mode = "RGBA"
    # A second copy of a large picture would not fit into the memory.
    return picture if picture.mode == mode else picture.convert(mode)


def _written(
    picture: Image.Image, *, as_photo: bool
) -> tuple[Literal["image/jpeg", "image/png"], bytes]:
    """Return a file with the picture that is small enough, and its kind."""
    if not as_photo:
        data = _file(picture, "PNG")
        if len(data) <= MOST_BYTES:
            return "image/png", data
    picture = _on_white(picture)
    for quality in _QUALITIES:
        data = _file(picture, "JPEG", quality)
        if len(data) <= MOST_BYTES:
            break
    return "image/jpeg", data


def _on_white(picture: Image.Image) -> Image.Image:
    if picture.mode != "RGBA":
        return picture
    white = Image.new("RGBA", picture.size, "white")
    white.alpha_composite(picture)
    return white.convert("RGB")


def _file(picture: Image.Image, kind: str, quality: int = 0) -> bytes:
    written = BytesIO()
    picture.save(written, kind, quality=quality)
    return written.getvalue()
