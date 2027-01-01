"""An agent reads a document where it lies, with the tool that reads files."""

from __future__ import annotations

import zipfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import docx
import openpyxl
import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_worker.reading.program import texts
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.folders import Folders, Source
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools import files
from benethos_officina_worker.tools.files import read_file
from benethos_officina_worker.tools.surroundings import Surroundings

# A PDF that consists of plain characters alone.
PDF = b"""%PDF-1.4
1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj
2 0 obj <</Type/Pages/Kids[3 0 R]/Count 1>> endobj
3 0 obj <</Type/Page/Parent 2 0 R/MediaBox[0 0 99 99]/Contents 5 0 R
/Resources<</Font<</F 4 0 R>>>>>> endobj
4 0 obj <</Type/Font/Subtype/Type1/BaseFont/Helvetica>> endobj
5 0 obj <</Length 30>> stream
BT /F 9 Tf (The text) Tj ET
endstream endobj
trailer <</Root 1 0 R>>
startxref
0
%%EOF
"""


def _word(*paragraphs: str) -> bytes:
    document, written = docx.Document(), BytesIO()
    for text in paragraphs:
        document.add_paragraph(text)
    document.save(written)
    return written.getvalue()


def _excel(*values: str) -> bytes:
    book, written = openpyxl.Workbook(), BytesIO()
    book.worksheets[0].append(values)
    book.save(written)
    return written.getvalue()


class Context:
    """What a tool sees of the run of its agent."""

    def __init__(self, folder: Path, opened_here: Any) -> None:
        self.parts = Parts(folder / "workplace")
        self.parts.folder.mkdir()
        self.parts.make()
        (self.parts.folder / "working-copy").mkdir()
        self.copy = self.parts.working_copy
        # What lies behind the link parking.
        self.source = folder / "source"
        self.source.mkdir()
        no_tree: Any = None
        self.deps = Surroundings(
            self.parts,
            no_tree,
            reader=Reader(opened_here),
            folders=Folders(AsyncMock(return_value=Source(self.source, None))),
        )


@pytest.fixture
def context(tmp_path: Path, opened_here: Any) -> Any:
    return Context(tmp_path, opened_here)


async def test_a_document_is_read_in_parts_from_every_place(
    context: Any, opened_here: Any
) -> None:
    content = _word("Müller", "two", "three")
    # What the file holds counts, and not its name.
    (context.copy / "fees.pdf").write_bytes(content)
    (context.parts.temp / "fees.docx").write_bytes(content)
    (context.source / "fees.docx").write_bytes(content)
    about = "[This is the text of a Word document, without its layout.]"
    first = await read_file(context, "fees.pdf", most_lines=2)
    assert first == (
        f"{about}\n1\tMüller\n2\ttwo\n[The file goes on at line 3. It has 3 lines.]"
    )
    third = f"{about}\n3\tthree"
    assert await read_file(context, "fees.docx", 3, place="temp") == third
    behind = str(await read_file(context, "fees.docx", 3, place="parking"))
    assert "from the link parking" in behind
    assert behind.endswith(third)
    with pytest.raises(ToolFailed, match="no line 4"):
        await read_file(context, "fees.pdf", 4)
    # The same content needs no second container.
    assert opened_here.opened == 1


async def test_a_pdf_and_a_table_are_read_too(context: Any) -> None:
    (context.copy / "plain.txt").write_bytes(PDF)
    assert str(await read_file(context, "plain.txt")).splitlines() == [
        "[This is the text of a PDF, without its layout.]",
        "1\t[Page 1 of 1]",
        "2\tThe text",
    ]
    (context.copy / "fees.xlsx").write_bytes(_excel("Müller", "3 €"))
    about, *_, row = str(await read_file(context, "fees.xlsx")).splitlines()
    assert about == "[This is the text of an Excel table, without its layout.]"
    assert "Müller" in row


async def test_a_text_that_speaks_of_a_pdf_stays_a_text(
    context: Any, opened_here: Any
) -> None:
    (context.copy / "kinds.py").write_text('MARK = b"%PDF-"\n')
    assert await read_file(context, "kinds.py") == '1\tMARK = b"%PDF-"'
    assert opened_here.opened == 0


async def test_a_file_that_is_not_opened_says_why(
    context: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    packed = BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("a.txt", "words")
    (context.copy / "all.zip").write_bytes(packed.getvalue())
    with pytest.raises(ToolFailed) as told:
        await read_file(context, "all.zip")
    assert str(told.value).startswith("all.zip is of a kind that is not read here.")
    assert str(told.value).endswith(
        "An agent that runs commands can work on it with one."
    )
    (context.copy / "half.docx").write_bytes(_word("one")[:2_000])
    with pytest.raises(ToolFailed, match="The file is damaged"):
        await read_file(context, "half.docx")
    with monkeypatch.context() as smaller, pytest.raises(ToolFailed) as told:
        smaller.setattr(files, "MAX_FILE", 20)
        await read_file(context, "half.docx")
    assert "No larger picture or document is opened." in str(told.value)
    context.deps = replace(context.deps, reader=None)
    with pytest.raises(ToolFailed, match="this worker cannot open other files"):
        await read_file(context, "half.docx")


async def test_an_agent_is_told_that_a_document_is_longer(
    context: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(texts.Room.__init__, "__defaults__", (8,))
    (context.copy / "fees.docx").write_bytes(_word("one", "two", "three"))
    first, *_ = str(await read_file(context, "fees.docx")).splitlines()
    assert "The document is longer than this text. An agent that runs" in first


async def test_a_coordinator_reads_the_documents_among_its_papers_alone(
    context: Any,
) -> None:
    (context.copy / "docs").mkdir()
    (context.copy / "docs" / "fees.docx").write_bytes(_word("one"))
    context.deps = replace(context.deps, works_in=context.copy, papers=("docs",))
    assert "1\tone" in str(await read_file(context, "docs/fees.docx"))
    context.deps = replace(context.deps, papers=("README.md",))
    with pytest.raises(ToolFailed, match="is none of the papers"):
        await read_file(context, "docs/fees.docx")
