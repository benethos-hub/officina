"""An agent looks at a page of a PDF. These tests make the PDFs."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

from benethos_officina_worker.reading.program import pictures
from benethos_officina_worker.reading.program.answers import (
    Document,
    Picture,
    Refused,
)
from benethos_officina_worker.reading.program.main import prepared
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.files import read_file
from benethos_officina_worker.tools.opening import about_document
from benethos_officina_worker.tools.pictures import Pictures
from benethos_officina_worker.tools.project_files import read_project_file
from benethos_officina_worker.tools.surroundings import FileContent, Surroundings

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
PAPER = (595.28, 841.89)


def _stream(content: bytes) -> DecodedStreamObject:
    stream = DecodedStreamObject()
    stream.set_data(content)
    return stream


def _filled(colour: tuple[int, ...], width: float, height: float) -> bytes:
    """Return the words of a PDF that fill the upper half of a page."""
    red, green, blue = (one / 255 for one in colour)
    half = height / 2
    return f"{red} {green} {blue} rg 0 {half} {width} {half} re f".encode()


def _pdf(
    *colours: tuple[int, ...], size: tuple[float, float] = PAPER, turned: int = 0
) -> PdfWriter:
    """Return a PDF without a text, as a scanner makes it."""
    made = PdfWriter()
    for colour in colours:
        page = made.add_blank_page(*size)
        page[NameObject("/Contents")] = made._add_object(
            _stream(_filled(colour, *size))
        )
        page.rotate(turned)
    return made


def _written(made: PdfWriter) -> bytes:
    written = BytesIO()
    made.write(written)
    return written.getvalue()


def _drawn(content: bytes, page: int = 1) -> tuple[Picture, Image.Image]:
    answer, data = prepared(content, page)
    assert isinstance(answer, Picture), answer
    with Image.open(BytesIO(data)) as picture:
        picture.load()
    assert answer.kind == Image.MIME[str(picture.format)]
    assert answer.original == answer.shown == picture.size
    return answer, picture


def test_the_page_that_is_asked_for_is_drawn() -> None:
    content = _written(_pdf(RED, GREEN, BLUE))
    for number, colour in enumerate((RED, GREEN, BLUE), 1):
        answer, picture = _drawn(content, number)
        assert answer.pages == 3
        assert picture.getpixel((10, 10)) == colour
        # What nobody drew on is paper.
        assert picture.getpixel((10, picture.height - 10)) == (255, 255, 255)


@pytest.mark.parametrize(
    "size", [PAPER, (841.89, 595.28), (3, 4), (2_384, 3_370), (14_400, 200), (99, 99)]
)
def test_a_page_is_as_large_as_a_model_takes_a_picture(
    size: tuple[float, float],
) -> None:
    _, picture = _drawn(_written(_pdf(RED, size=size)))
    # The size of the paper decides on the shape alone, so a page cannot be made large.
    assert max(picture.size) <= pictures.LONGEST_SIDE
    assert pictures.fitting(*picture.size) == picture.size
    larger = tuple(round(one * 1.03) for one in picture.size)
    assert pictures.fitting(*larger) != larger
    shape = picture.width / picture.height
    assert shape == pytest.approx(size[0] / size[1], rel=0.02)


def test_a_page_that_lies_on_its_side_is_turned() -> None:
    _, picture = _drawn(_written(_pdf(RED, turned=90)))
    assert picture.width > picture.height
    assert picture.getpixel((picture.width - 10, 10)) == RED
    assert picture.getpixel((10, 10)) == (255, 255, 255)


def test_what_was_filled_into_a_form_is_on_the_page() -> None:
    made = _pdf(RED)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica-Bold"),
        }
    )
    field = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject("name"),
            NameObject("/V"): TextStringObject("MMMMMM"),
            NameObject("/F"): NumberObject(4),
            NameObject("/DA"): TextStringObject("/F1 80 Tf 0 0 1 rg"),
            NameObject("/Rect"): ArrayObject(map(FloatObject, (50, 100, 550, 300))),
        }
    )
    place = made._add_object(field)
    made.pages[0][NameObject("/Annots")] = ArrayObject([place])
    made.root_object[NameObject("/AcroForm")] = DictionaryObject(
        {
            NameObject("/Fields"): ArrayObject([place]),
            NameObject("/DR"): DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            ),
        }
    )
    _, picture = _drawn(_written(made))
    colours = picture.getcolors(1 << 24) or []
    assert BLUE in [colour for _, colour in colours]


def _with_password() -> bytes:
    made = _pdf(RED)
    made.encrypt("a word", algorithm="AES-256")
    return _written(made)


@pytest.mark.parametrize(
    ("content", "page", "answer"),
    [
        (_written(_pdf(RED, RED)), 3, Refused("no_page", 2)),
        (_written(_pdf(RED, RED)), 0, Refused("no_page", 2)),
        (_written(_pdf(RED, RED)), -1, Refused("no_page", 2)),
        (_with_password(), 1, Refused("password")),
        (_written(_pdf(RED))[:300], 1, Refused("broken")),
        (_written(_pdf(RED, size=(3_000_000, 200))), 1, Refused("page_size")),
    ],
)
def test_a_page_that_is_not_drawn_says_why(
    content: bytes, page: int, answer: Refused
) -> None:
    assert prepared(content, page) == (answer, b"")


class Context:
    """What a tool sees of the run of its agent."""

    def __init__(self, folder: Path, opened_here: Any) -> None:
        parts = Parts(folder / "workplace")
        parts.folder.mkdir()
        parts.make()
        self.copy = parts.folder / "working-copy"
        self.copy.mkdir()
        self.content = _written(_pdf(RED, BLUE))
        (self.copy / "plan.pdf").write_bytes(self.content)
        no_tree: Any = None
        self.deps = Surroundings(
            parts,
            no_tree,
            reader=Reader(opened_here),
            pictures=Pictures(sees=True),
            files=self,  # type: ignore[arg-type]
        )

    async def read(self, name: str, version: int | None) -> FileContent:
        return FileContent(name, version or 4, self.content)


@pytest.fixture
def context(tmp_path: Path, opened_here: Any) -> Any:
    return Context(tmp_path, opened_here)


async def test_an_agent_looks_at_a_page_with_both_tools(
    context: Any, opened_here: Any
) -> None:
    for read, name in (
        (read_file, "Page 2 of plan.pdf"),
        (read_project_file, "Page 2 of plan.pdf, version 4,"),
    ):
        about, picture = await read(context, "plan.pdf", page=2)
        assert about.startswith(f"[{name} is drawn here with ")
        assert about.endswith(" pixels. The number of pages is 2.]")
        assert isinstance(picture, BinaryImage)
        with Image.open(BytesIO(picture.data)) as drawn:
            assert drawn.getpixel((10, 10)) == BLUE
    # The same page needs no second container. Another page does.
    assert opened_here.opened == 1
    await read_file(context, "plan.pdf", page=1)
    assert (opened_here.opened, context.deps.pictures.count) == (2, 3)


async def test_an_agent_that_gets_no_text_is_told_of_the_pages(context: Any) -> None:
    for read in (read_file, read_project_file):
        with pytest.raises(ToolFailed) as told:
            await read(context, "plan.pdf")
        assert str(told.value) == (
            "plan.pdf is a PDF without a text. Each page is a picture, such as one of a"
            " scanner. The number of pages is 2. Give page to look at one of them."
        )
        with pytest.raises(ToolFailed, match=r"the last one is page 2\."):
            await read(context, "plan.pdf", page=3)
    context.deps.pictures.sees = False
    with pytest.raises(ToolFailed, match="Ask for the text"):
        await read_file(context, "plan.pdf")
    with pytest.raises(ToolFailed, match="your model takes none"):
        await read_file(context, "plan.pdf", page=1)
    assert context.deps.pictures.count == 0


async def test_only_a_pdf_has_pages(context: Any, opened_here: Any) -> None:
    (context.copy / "notes.txt").write_text("words")
    with pytest.raises(ToolFailed, match=r"notes\.txt is no PDF\. Read it without"):
        await read_file(context, "notes.txt", page=1)
    context.content = b"words"
    with pytest.raises(ToolFailed, match="is no PDF"):
        await read_project_file(context, "notes.txt", page=1)
    assert opened_here.opened == 0


@pytest.mark.parametrize(
    ("pages", "told"),
    [
        ((), ""),
        ((2,), "2"),
        ((2, 5, 6, 7, 9, 10), "2, 5-7, 9-10"),
        (
            tuple(range(1, 100, 2)),
            ", ".join(map(str, range(1, 40, 2))) + " and more",
        ),
    ],
)
def test_an_agent_is_told_which_pages_have_no_text(
    pages: tuple[int, ...], told: str
) -> None:
    about = about_document(Document("pdf", 100, cut=False, without_text=pages))
    if told:
        assert f" No text is on these pages: {told}. Give page to look at one" in about
    else:
        assert "these pages" not in about
