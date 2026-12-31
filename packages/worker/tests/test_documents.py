"""An agent gets the text of a document from the program that runs in a container.

These tests call its functions. The documents are made here.
"""

from __future__ import annotations

import io
import json
import sys
import zipfile
from collections.abc import Callable
from datetime import date, datetime, time
from io import BytesIO
from typing import Any

import docx
import openpyxl
import pytest
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from openpyxl.chart import BarChart, Reference
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    TextStringObject,
)

from benethos_officina_worker.reading import program
from benethos_officina_worker.reading.program import main, texts
from benethos_officina_worker.reading.program.answers import Document, Refused
from benethos_officina_worker.reading.program.main import prepared
from benethos_officina_worker.reading.program.numbering import Numbers

MORE = texts.GOES_ON


def _text_of(content: bytes) -> tuple[Document, list[str]]:
    answer, data = prepared(content)
    assert isinstance(answer, Document), answer
    return answer, data.decode().split("\n")


def _with(content: bytes, name: str, change: Callable[[bytes], bytes]) -> bytes:
    """Return an archive in which one file is another one."""
    written = BytesIO()
    with (
        zipfile.ZipFile(BytesIO(content)) as old,
        zipfile.ZipFile(written, "w", zipfile.ZIP_DEFLATED) as new,
    ):
        assert name in old.namelist()
        for one in old.namelist():
            part = old.read(one)
            new.writestr(one, change(part) if one == name else part)
    return written.getvalue()


# PDF


def _names(**entries: Any) -> DictionaryObject:
    return DictionaryObject(
        {NameObject(f"/{name}"): value for name, value in entries.items()}
    )


def _pdf_of(*pages: str) -> PdfWriter:
    made = PdfWriter()
    font = _names(
        Type=NameObject("/Font"),
        Subtype=NameObject("/Type1"),
        BaseFont=NameObject("/Helvetica"),
        Encoding=NameObject("/WinAnsiEncoding"),
    )
    for text in pages:
        page = made.add_blank_page(595, 842)
        page[NameObject("/Resources")] = _names(Font=_names(F1=font))
        shown = b"".join(
            b"(%s) Tj T* " % one.encode("cp1252") for one in text.split("\n")
        )
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 14 TL 72 720 Td %sET" % shown if text else b"")
        page[NameObject("/Contents")] = made._add_object(content)
    return made


def _written(document: Any) -> bytes:
    written = BytesIO()
    (document.write if isinstance(document, PdfWriter) else document.save)(written)
    return written.getvalue()


def test_a_pdf_comes_page_by_page() -> None:
    content = _written(_pdf_of("Fees for Müller\nStraße 5, 3 € an hour", "", "The end"))
    answer, lines = _text_of(content)
    assert answer == Document("pdf", 3, cut=False, without_text=(2,))
    assert lines == [
        "[Page 1 of 3]",
        "Fees for Müller",
        "Straße 5, 3 € an hour",
        "[Page 2 of 3]",
        "[This page holds no text. It can hold a picture.]",
        "[Page 3 of 3]",
        "The end",
    ]
    # Something can stand in front of it.
    assert _text_of(b"\r\n" + content) == (answer, lines)


def test_a_pdf_without_a_text_is_a_scan() -> None:
    assert prepared(_written(_pdf_of("", ""))) == (Refused("scan", 2), b"")


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-128", "AES-256"])
def test_only_a_password_that_a_reader_needs_is_in_the_way(algorithm: str) -> None:
    for password in ("", "a word"):
        made = _pdf_of("The text")
        made.encrypt(password, "another word", algorithm=algorithm)
        answer, text = prepared(_written(made))
        if password:
            assert (answer, text) == (Refused("password"), b"")
        else:
            assert text == b"[Page 1 of 1]\nThe text"


def test_a_page_that_is_broken_leaves_the_others() -> None:
    made = _pdf_of("one", "two", "three")
    made.pages[1]["/Contents"].get_object()[NameObject("/Filter")] = NameObject("/X")
    _, lines = _text_of(_written(made))
    assert lines[2:] == [
        *("[Page 2 of 3]", "[This page cannot be read.]", "[Page 3 of 3]", "three")
    ]


def test_what_was_filled_into_a_form_is_a_part_of_the_text() -> None:
    made = _pdf_of("")
    fields = (
        _names(T=TextStringObject("name"), FT=NameObject("/Tx"))
        | _names(V=TextStringObject("Müller")),
        _names(T=TextStringObject("street"), FT=NameObject("/Tx")),
    )
    made._root_object[NameObject("/AcroForm")] = _names(
        Fields=ArrayObject([made._add_object(DictionaryObject(one)) for one in fields])
    )
    _, lines = _text_of(_written(made))
    assert lines[2:] == [
        "[What was filled into the fields of this form]",
        "name: Müller",
    ]


# Word


def _picture() -> BytesIO:
    written = BytesIO()
    Image.new("RGB", (20, 10), "red").save(written, "PNG")
    return written


def test_a_word_document_comes_in_the_order_of_its_parts() -> None:
    document = docx.Document()
    document.add_heading("Parking fees", 0)
    document.add_heading("The prices", 2)
    paragraph = document.add_paragraph("An hour costs ")
    paragraph.add_run("3 €").bold = True
    paragraph.add_run(" für Müller.")
    for text in ("first", "", "third"):
        document.add_paragraph(text, style="List Number")
    document.add_paragraph("a point", style="List Bullet")
    table = document.add_table(2, 3)
    for number, text in enumerate(("hours", "euros\nof it tax", "note")):
        table.cell(0, number).text = text
    table.cell(1, 0).merge(table.cell(1, 1)).text = "two"
    table.cell(1, 2).text = "three"
    document.add_picture(_picture())
    document.add_paragraph("The end")
    document.sections[0].header.paragraphs[0].text = "A town"
    document.sections[0].footer.paragraphs[0].text = "Page 1"
    answer, lines = _text_of(_written(document))
    assert answer == Document("word", None, cut=False)
    assert lines == [
        "[At the top of the pages: A town]",
        "# Parking fees",
        "## The prices",
        "An hour costs 3 € für Müller.",
        "1. first",
        # Word counts the empty one too.
        "3. third",
        "- a point",
        "| hours | euros / of it tax | note |",
        "| two |  | three |",
        "[Picture]",
        "The end",
        "[At the bottom of the pages: Page 1]",
    ]


def _paragraph(content: str) -> Any:
    names = nsdecls("w", "wp", "a", "pic", "c", "m")
    more = (
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
        ' xmlns:v="urn:schemas-microsoft-com:vml"'
    )
    return parse_xml(f"<w:p {names} {more}>{content}</w:p>")


def _run(text: str) -> str:
    return f"<w:r><w:t>{text}</w:t></w:r>"


BOX = f"<w:txbxContent><w:p>{_run('in a box')}</w:p></w:txbxContent>"


@pytest.mark.parametrize(
    ("content", "wanted"),
    [
        (
            f"<w:sdt><w:sdtContent>{_run('filled in')}</w:sdtContent></w:sdt>",
            "filled in",
        ),
        (f"<w:hyperlink>{_run('a link')}</w:hyperlink>", "a link"),
        (f"a {_run('kept')}<w:ins>{_run(' and new')}</w:ins>", "kept and new"),
        (
            f"{_run('kept')}<w:del><w:r><w:delText>gone</w:delText></w:r></w:del>",
            "kept",
        ),
        (f"{_run('left')}<w:r><w:tab/></w:r>{_run('right')}", "left\tright"),
        (
            "<w:r><w:instrText>PAGE</w:instrText></w:r>"
            f"<w:fldSimple w:instr='PAGE'>{_run('7')}</w:fldSimple>",
            "7",
        ),
        (
            "<w:r><mc:AlternateContent><mc:Choice Requires='wps'><w:drawing>"
            f"{BOX}</w:drawing></mc:Choice><mc:Fallback><w:pict>{BOX}</w:pict>"
            "</mc:Fallback></mc:AlternateContent></w:r>",
            "[Box: in a box]",
        ),
        (
            "<w:r><w:drawing><wp:docPr id='1' descr='The car park'/><pic:pic/>"
            "</w:drawing></w:r>",
            "[Picture: The car park]",
        ),
        ("<w:r><w:pict><v:imagedata/></w:pict></w:r>", "[Picture]"),
        ("<w:r><w:drawing><c:chart/></w:drawing></w:r>", "[Chart]"),
        ("<w:r><w:drawing><a:graphic/></w:drawing></w:r>", "[Drawing]"),
        (
            f"{_run('So ')}<m:oMath><m:r><m:t>a=</m:t></m:r><m:r><m:t>b</m:t></m:r>"
            "</m:oMath>",
            "So [Formula: a=b]",
        ),
        ("<w:pPr><w:outlineLvl w:val='2'/></w:pPr>" + _run("Deep"), "### Deep"),
        ("<w:pPr><w:pStyle w:val='TOCHeading'/></w:pPr>" + _run("List"), "List"),
    ],
)
def test_nothing_that_word_puts_around_a_text_hides_it(
    content: str, wanted: str
) -> None:
    document = docx.Document()
    document.element.body.insert(0, _paragraph(content))
    assert _text_of(_written(document))[1] == [wanted]


def test_the_notes_stand_at_the_end_in_the_order_of_the_text() -> None:
    document = docx.Document()
    note = "<w:footnote w:id='{}'><w:p>{}</w:p></w:footnote>"
    notes = (
        f"<w:footnotes {nsdecls('w')}>{note.format(0, _run('no note'))}"
        f"{note.format(1, _run('the later one'))}{note.format(2, _run('the first'))}"
        "</w:footnotes>"
    )
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    part = Part(PackURI("/word/footnotes.xml"), f"{kind}.footnotes+xml", notes.encode())
    document.part.relate_to(part, RELATIONSHIP_TYPE.FOOTNOTES)
    sign = "<w:r><w:footnoteReference w:id='{}'/></w:r>"
    document.element.body.insert(
        0, _paragraph(_run("One") + sign.format(2) + _run(" two") + sign.format(1))
    )
    paragraph = document.add_paragraph()
    document.add_comment(paragraph.add_run("Three"), "Is this right?", "A person", "P")
    assert _text_of(_written(document))[1] == [
        "One[footnote 1] two[footnote 2]",
        "Three[comment 1]",
        "[Footnote 1: the first]",
        "[Footnote 2: the later one]",
        "[Comment 1: Is this right?]",
    ]


def _level(number: int, form: str, text: str, start: int = 1) -> str:
    return (
        f'<w:lvl w:ilvl="{number}"><w:start w:val="{start}"/>'
        f'<w:numFmt w:val="{form}"/><w:lvlText w:val="{text}"/></w:lvl>'
    )


def _rules(*levels: str, name: int = 1, lists: str = "") -> Any:
    """Return the rules for a list of that name, and for others beside it."""
    return parse_xml(
        f"<w:numbering {nsdecls('w')}><w:abstractNum w:abstractNumId='{name}'>"
        f"{''.join(levels)}</w:abstractNum><w:num w:numId='{name}'>"
        f"<w:abstractNumId w:val='{name}'/></w:num>{lists}</w:numbering>"
    )


def test_a_list_that_uses_a_list_style_has_the_numbers_of_the_style() -> None:
    linking = (
        "<w:abstractNum w:abstractNumId='2'><w:numStyleLink w:val='Clauses'/>"
        "</w:abstractNum><w:num w:numId='2'><w:abstractNumId w:val='2'/></w:num>"
    )
    style = "<w:styleLink w:val='Clauses'/>"
    numbers = Numbers(_rules(style, _level(0, "decimal", "%1."), lists=linking))
    # Word counts the list of the style and the one that uses it apart.
    shown = [numbers.next(one, 0) for one in "22112"]
    assert shown == ["1.", "2.", "1.", "2.", "3."]


def test_paragraphs_are_counted_as_word_counts_them() -> None:
    numbers = Numbers(
        _rules(
            _level(0, "decimal", "%1."),
            _level(1, "decimal", "%1.%2"),
            _level(2, "lowerLetter", "%3)"),
            _level(3, "bullet", "·"),
            lists=(
                "<w:num w:numId='2'><w:abstractNumId w:val='1'/></w:num>"
                "<w:num w:numId='3'><w:abstractNumId w:val='1'/><w:lvlOverride"
                " w:ilvl='0'><w:startOverride w:val='7'/></w:lvlOverride></w:num>"
            ),
        )
    )
    for number, level, wanted in (
        *(("1", 0, "1."), ("1", 1, "1.1"), ("1", 1, "1.2"), ("1", 2, "a)")),
        *(("1", 2, "b)"), ("1", 3, "-"), ("1", 1, "1.3"), ("1", 2, "a)")),
        *(("1", 0, "2."), ("1", 1, "2.1")),
        # Another list with the same rules counts on, unless it says where it begins.
        *(("2", 0, "3."), ("3", 0, "7."), ("3", 0, "8."), ("3", 1, "8.1")),
        # A list that the file does not describe.
        *(("9", 0, "-"), ("1", 8, "-")),
    ):
        assert numbers.next(number, level) == wanted


@pytest.mark.parametrize(
    ("form", "start", "wanted"),
    [
        *(
            ("decimal", 0, "0"),
            ("decimalZero", 5, "05"),
            ("lowerRoman", 1994, "mcmxciv"),
        ),
        *(("upperRoman", 4, "IV"), ("upperLetter", 26, "Z"), ("lowerLetter", 28, "bb")),
        *(("none", 3, "-"), ("chicago", 3, "3")),
    ],
)
def test_a_number_has_the_form_that_the_list_names(
    form: str, start: int, wanted: str
) -> None:
    assert Numbers(_rules(_level(0, form, "%1", start))).next("1", 0) == wanted


def test_a_heading_has_its_number_from_its_style() -> None:
    document = docx.Document()
    levels = (_level(0, "decimal", "§ %1"), _level(1, "decimal", "%1.%2"))
    document.part.numbering_part.element.extend(_rules(*levels, name=90))
    for level in (0, 1):
        style = document.styles[f"Heading {level + 1}"].element
        style.get_or_add_pPr().append(
            parse_xml(
                f"<w:numPr {nsdecls('w')}><w:ilvl w:val='{level}'/>"
                "<w:numId w:val='90'/></w:numPr>"
            )
        )
    for text, level in (("Fees", 1), ("Cars", 2), ("Bikes", 2), ("Fines", 1)):
        document.add_heading(text, level)
    assert _text_of(_written(document))[1] == [
        *("# § 1 Fees", "## 1.1 Cars", "## 1.2 Bikes", "# § 2 Fines")
    ]


def test_a_document_with_macros_is_read_like_any_other() -> None:
    document = docx.Document()
    document.add_paragraph("The text")
    old = b"openxmlformats-officedocument.wordprocessingml.document.main+xml"
    new = b"ms-word.document.macroEnabled.main+xml"
    content = _with(
        _written(document), "[Content_Types].xml", lambda it: it.replace(old, new)
    )
    assert _text_of(content)[1] == ["The text"]


# Excel


def test_each_cell_of_a_table_can_be_named() -> None:
    book = openpyxl.Workbook()
    fees = book.active
    assert fees is not None
    fees.title = "Fees"
    fees.append(["hours", "euros", "sum"])
    fees.append([2, 0.1 + 0.2, "=A2*B2", True])
    fees["E5"], fees["F5"] = date(2026, 12, 30), datetime(2026, 12, 30, 14, 5, 7)
    fees["G5"], fees["AB5"] = time(8, 30), "Müller\nStraße 5, 3 €"
    old = book.create_sheet("Old")
    old.sheet_state = "hidden"
    old["B2"] = 12
    book.create_sheet("Later")
    chart = BarChart()
    chart.add_data(Reference(fees, min_col=1, min_row=1, max_row=2))
    book.create_chartsheet("Drawn").add_chart(chart)
    answer, lines = _text_of(_written(book))
    assert answer == Document("excel", 4, cut=False)
    assert lines == [
        "[Sheet 1 of 4: Fees]",
        "row 1 | A: hours | B: euros | C: sum",
        # Nobody calculated the formula so far.
        "row 2 | A: 2 | B: 0.3 | C: =A2*B2 | D: TRUE",
        "row 5 | E: 2026-12-30 | F: 2026-12-30 14:05:07 | G: 08:30:00"
        " | AB: Müller / Straße 5, 3 €",
        "[Sheet 2 of 4: Old. It is hidden.]",
        "row 2 | B: 12",
        "[Sheet 3 of 4: Later]",
        "[This sheet is empty.]",
        "[Sheet 4 of 4: Drawn. It is a chart.]",
    ]


SHEET = "xl/worksheets/sheet1.xml"


def _table(rows: str) -> bytes:
    """Return a workbook of two sheets, with these rows in the first one."""
    book = openpyxl.Workbook()
    book.create_sheet("After")["A1"] = "still here"

    empty = b"<sheetData></sheetData>"
    content = _written(book)
    with zipfile.ZipFile(BytesIO(content)) as archive:
        assert empty in archive.read(SHEET)
    filled = b"<sheetData>%s</sheetData>" % rows.encode()
    return _with(content, SHEET, lambda sheet: sheet.replace(empty, filled))


def test_of_a_formula_the_stored_value_is_shown() -> None:
    cells = (
        '<c r="A1"><f>1+1</f><v>2</v></c><c r="B1" t="str"><f>"x"</f><v>x</v></c>'
        # It came to an empty text. That is no formula without a value.
        '<c r="C1" t="str"><f>""</f><v></v></c><c r="D1"><f>1+3</f></c>'
        '<c r="E1" t="e"><f>1/0</f><v>#DIV/0!</v></c>'
        '<c r="F1"><f t="array" ref="F1:F2">A1:A2</f></c>'
    )
    _, lines = _text_of(_table(f'<row r="1">{cells}</row>'))
    assert lines[1] == "row 1 | A: 2 | B: x | D: =1+3 | E: #DIV/0! | F: =A1:A2"


def test_a_table_with_a_hundred_thousand_rows_is_read_to_its_end() -> None:
    row = '<row r="{0}"><c r="A{0}"><v>{0}</v></c></row>'
    content = _table("".join(row.format(number) for number in range(1, 100_001)))
    answer, lines = _text_of(content)
    assert answer == Document("excel", 2, cut=False)
    assert lines[100_000] == "row 100000 | A: 100000"
    assert lines[-2:] == ["[Sheet 2 of 2: After]", "row 1 | A: still here"]


def test_a_text_that_is_too_long_is_cut_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(texts.Room.__init__, "__defaults__", (25_000,))
    row = '<row r="{0}"><c r="A{0}"><v>{0}</v></c></row>'
    content = _table("".join(row.format(number) for number in range(1, 2_001)))
    answer, lines = _text_of(content)
    assert answer == Document("excel", 2, cut=True)
    # The sheet after it still has its place.
    at = lines.index(MORE)
    assert lines[at - 1].startswith("row ")
    assert lines[at + 1 :] == ["[Sheet 2 of 2: After]", "row 1 | A: still here"]
    document = docx.Document()
    for number in range(1_500):
        document.add_paragraph(f"The paragraph {number}")
    answer, lines = _text_of(_written(document))
    assert answer == Document("word", None, cut=True)
    assert lines[-1] == MORE


def test_a_sheet_that_is_broken_leaves_what_can_be_read() -> None:
    row = '<row r="{0}"><c r="A{0}"><v>{1}</v></c></row>'
    _, lines = _text_of(_table(row.format(1, 5) + row.format(2, "five")))
    assert lines == [
        "[Sheet 1 of 2: Sheet]",
        "row 1 | A: 5",
        "[What comes after this in the sheet cannot be read.]",
        "[Sheet 2 of 2: After]",
        "row 1 | A: still here",
    ]


# What holds for every kind


def test_a_text_holds_nothing_that_nobody_can_read() -> None:
    room = texts.Room()
    given = "one\x00\r\ntwo\x0cthree  \nfo\ufeffur\x07\u2028five"
    assert list(room.fill([given])) == ["one", "two", "three", "four", "five"]


def test_the_room_is_that_of_all_parts_together() -> None:
    room = texts.Room(20)
    assert list(room.fill(["one", "two"], 8)) == ["one", "two"]
    assert not room.cut
    assert list(room.fill(["twelve signs"])) == [MORE]


def test_a_line_that_is_too_long_is_broken_at_a_space() -> None:
    text = "word " * 1_000
    lines = list(texts.Room().fill([text, "x" * 4_500]))
    assert [len(line) for line in lines] == [2_000, 2_000, 999, 2_000, 2_000, 500]
    assert "".join(lines[:3]) == text.rstrip()


def test_a_document_that_takes_too_long_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(texts, "_MOST_TIME", -1)
    room = texts.Room()
    assert list(room.fill(["one", "two"])) == [MORE]
    assert room.cut


def test_a_document_that_unpacks_to_far_too_much_is_not_opened() -> None:
    document = _written(docx.Document())
    written = BytesIO(document)
    with (
        zipfile.ZipFile(written, "a", zipfile.ZIP_DEFLATED) as archive,
        archive.open("word/media/image1.bmp", "w") as file,
    ):
        for _ in range(201):
            file.write(bytes(1_000_000))
    assert len(written.getvalue()) < 1_000_000
    assert prepared(written.getvalue()) == (Refused("too_large"), b"")


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"", "unknown"),
        (b"A text", "unknown"),
        (b"RIFF1234WAVE", "unknown"),
        (b"PK\x03\x04 and no archive", "broken"),
        (b"%PDF-1.7 and no document", "broken"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 an older document", "unknown"),
        (
            b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
            + bytes(500)
            + "EncryptedPackage".encode("utf-16-le"),
            "password",
        ),
    ],
)
def test_a_file_that_is_not_read_has_its_reason(content: bytes, reason: Any) -> None:
    assert prepared(content) == (Refused(reason), b"")


@pytest.mark.parametrize("name", ["a.txt", "[Content_Types].xml"])
def test_an_archive_that_is_no_document_is_unknown(name: str) -> None:
    written = BytesIO()
    with zipfile.ZipFile(written, "w") as archive:
        archive.writestr(name, "ms-excel.sheet.binary.macroEnabled.main")
    assert prepared(written.getvalue()) == (Refused("unknown"), b"")


@pytest.mark.parametrize(
    ("module", "library", "make"),
    [
        ("pdf", "pypdf", lambda: _written(_pdf_of("one"))),
        ("word", "docx.opc.package", lambda: _written(docx.Document())),
        ("excel", "openpyxl", lambda: _written(openpyxl.Workbook())),
        ("pictures", "PIL", lambda: _picture().getvalue()),
    ],
)
def test_a_library_that_the_image_lacks_is_the_reason(
    module: str,
    library: str,
    make: Callable[[], bytes],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = make()
    monkeypatch.delattr(program, module, raising=False)
    monkeypatch.delitem(sys.modules, f"{program.__name__}.{module}", raising=False)
    monkeypatch.setitem(sys.modules, library, None)
    assert prepared(content) == (Refused("library"), b"")


def test_the_answer_is_one_line_in_front_of_what_follows(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def loud(content: bytes, page: int | None) -> Any:
        print("a library says something")
        assert page == 3
        return Document("pdf", 2, cut=False), content.upper()

    monkeypatch.setattr(main, "prepared", loud)
    monkeypatch.setattr(sys, "argv", ["-c", "9", "3"])
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(BytesIO(b"one\ntwo")))
    written = io.TextIOWrapper(BytesIO())
    monkeypatch.setattr(sys, "stdout", written)
    main.main()
    written.flush()
    raw = written.buffer
    assert isinstance(raw, BytesIO)
    line, _, rest = raw.getvalue().partition(b"\n")
    assert json.loads(line) == {
        "outcome": "document",
        "kind": "pdf",
        "parts": 2,
        "cut": False,
        "without_text": [],
    }
    assert rest == b"ONE\nTWO"
    assert "a library says something" in capsys.readouterr().err
