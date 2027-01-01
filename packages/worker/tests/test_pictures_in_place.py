"""An agent looks at a picture where it lies, with the tool that reads files."""

from __future__ import annotations

import os
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from PIL import Image
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage

from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.folders import Folders, Source
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools import files
from benethos_officina_worker.tools.files import read_file
from benethos_officina_worker.tools.pictures import Pictures
from benethos_officina_worker.tools.surroundings import Surroundings

COLOURS = {"copy": (255, 0, 0), "temp": (0, 128, 0), "source": (0, 0, 255)}


def _picture(colour: str) -> bytes:
    written = BytesIO()
    Image.new("RGB", (60, 40), COLOURS[colour]).save(written, "PNG")
    return written.getvalue()


class Context:
    """What a tool sees of the run of its agent."""

    def __init__(self, folder: Path, opened_here: Any) -> None:
        parts = Parts(folder / "workplace")
        parts.folder.mkdir()
        parts.make()
        (parts.folder / "working-copy" / "docs").mkdir(parents=True)
        # What lies behind the link parking.
        source = folder / "source"
        source.mkdir()
        self.copy = parts.working_copy
        (self.copy / "docs" / "chart.png").write_bytes(_picture("copy"))
        (parts.temp / "chart.png").write_bytes(_picture("temp"))
        (source / "chart.png").write_bytes(_picture("source"))
        no_tree: Any = None
        self.deps = Surroundings(
            parts,
            no_tree,
            reader=Reader(opened_here),
            pictures=Pictures(sees=True),
            folders=Folders(AsyncMock(return_value=Source(source, None))),
        )


@pytest.fixture
def context(tmp_path: Path, opened_here: Any) -> Any:
    return Context(tmp_path, opened_here)


@pytest.mark.parametrize(
    ("path", "place", "colour"),
    [
        ("docs/chart.png", None, "copy"),
        ("../temp/chart.png", None, "temp"),
        ("chart.png", "temp", "temp"),
        ("chart.png", "parking", "source"),
    ],
)
async def test_a_picture_is_shown_from_every_place(
    path: str, place: str | None, colour: str, context: Any
) -> None:
    shown = await read_file(context, path, place=place)
    assert isinstance(shown, list)
    about, picture = shown
    # What comes from behind a link says so in front.
    assert str(about).endswith(f"[{path} is a picture of 60 x 40 pixels.]")
    assert ("from the link parking" in str(about)) == (place == "parking")
    assert isinstance(picture, BinaryImage)
    with Image.open(BytesIO(picture.data)) as opened:
        assert opened.getpixel((5, 5)) == COLOURS[colour]
    assert context.deps.pictures.count == 1


async def test_an_agent_that_only_reads_sees_a_picture_too(context: Any) -> None:
    context.deps = replace(context.deps, works_in=context.copy)
    shown = await read_file(context, "docs/chart.png")
    assert isinstance(shown[1], BinaryImage)
    # A coordinator sees those among its papers and no other one.
    context.deps = replace(context.deps, papers=("docs",))
    assert isinstance((await read_file(context, "docs/chart.png"))[1], BinaryImage)
    context.deps = replace(context.deps, papers=("README.md",))
    with pytest.raises(ToolFailed, match="is none of the papers"):
        await read_file(context, "docs/chart.png")


async def test_what_the_file_holds_counts_and_not_its_name(
    context: Any, opened_here: Any
) -> None:
    (context.copy / "chart.txt").write_bytes(_picture("copy"))
    assert isinstance((await read_file(context, "chart.txt"))[1], BinaryImage)
    (context.copy / "text.png").write_text("GIF89a is the name of a form.")
    assert await read_file(context, "text.png") == "1\tGIF89a is the name of a form."
    (context.copy / "data.png").write_bytes(b"\x00\xff\x00")
    with pytest.raises(ToolFailed, match=r"^data\.png is no text in UTF-8\.$"):
        await read_file(context, "data.png")
    # Nothing but the picture took a container.
    assert opened_here.opened == 1


def _broken(context: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    chart = context.copy / "docs" / "chart.png"
    chart.write_bytes(chart.read_bytes()[:60])


def _too_large(context: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(files, "MAX_FILE", 20)


def _not_seen(context: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    context.deps.pictures.sees = False


def _not_opened(context: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    context.deps = replace(context.deps, reader=None)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_broken, "cannot be read. The file is damaged."),
        (
            _too_large,
            "has more than 0 megabytes. No larger picture or document is opened.",
        ),
        (_not_seen, "is a picture, and your model takes none."),
        (_not_opened, "is no text in UTF-8, and this worker cannot open other files."),
    ],
)
async def test_a_picture_that_is_not_shown_says_why(
    change: Any, reason: str, context: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    change(context, monkeypatch)
    with pytest.raises(ToolFailed) as told:
        await read_file(context, "docs/chart.png")
    assert str(told.value).startswith(f"docs/chart.png {reason}")
    assert context.deps.pictures.count == 0


async def test_no_picture_is_shown_from_outside(context: Any, tmp_path: Path) -> None:
    (tmp_path / "private.png").write_bytes(_picture("copy"))
    try:
        os.symlink(tmp_path / "private.png", context.copy / "link.png")
    except OSError:
        pytest.skip("this machine makes no links")
    for path in ("link.png", "../../private.png"):
        with pytest.raises(ToolFailed, match="outside the working directory"):
            await read_file(context, path)
