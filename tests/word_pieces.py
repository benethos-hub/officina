"""Word documents for tests, made of the pieces of a file, and what changes them.

Word writes more into a file than the library behind the program knows. Such pieces are
made here as they stand in the file.
"""

from __future__ import annotations

import json
import re
import zipfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from types import ModuleType
from typing import Any
from xml.etree.ElementTree import canonicalize

import pytest
from docx import Document
from docx.document import Document as WordDocument
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt

NAMES = (
    f"{nsdecls('w', 'r', 'a', 'wp', 'm')} xmlns:v='urn:schemas-microsoft-com:vml'"
    " xmlns:mc='http://schemas.openxmlformats.org/markup-compatibility/2006'"
    " xmlns:wps='http://schemas.microsoft.com/office/word/2010/wordprocessingShape'"
)


@dataclass
class Done:
    """What the program printed, and whether it did what it was asked for."""

    code: int
    out: str
    err: str


class Word:
    """Runs the program on the documents of a folder."""

    def __init__(
        self, program: ModuleType, folder: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._program, self.folder, self._capsys = program, folder, capsys

    def run(self, *arguments: str) -> Done:
        given = [str(self.folder / one) if "." in one else one for one in arguments]
        code = self._program.main(given)
        printed = self._capsys.readouterr()
        here = f"{self.folder}/".replace("\\", "/")
        out, err = (
            one.replace(f"{self.folder}\\", "").replace(here, "") for one in printed
        )
        return Done(code, out, err)

    def change(self, document: WordDocument | None, *changes: object) -> Done:
        """Change a document. Without one the newest result changes once more."""
        old, new = self.folder / "old.docx", self.folder / "new.docx"
        if document is None:
            new.replace(old)
        else:
            document.save(str(old))
            new.unlink(missing_ok=True)
        text = json.dumps(changes, ensure_ascii=False)
        (self.folder / "changes.json").write_text(text, encoding="utf-8")
        done = self.run("old.docx", "changes.json", "new.docx")
        if done.code == 0:
            # Word calls a file broken in which the look stands behind the text.
            for look, of in (("w:pPr", "w:p"), ("w:rPr", "w:r"), ("w:tcPr", "w:tc")):
                for one in self.made().element.iter(qn(of)):
                    assert not one.findall(qn(look))[1:]
                    assert one.find(qn(look)) in (None, one[0] if len(one) else None)
        return done

    def blocks(self, name: str = "new.docx", *options: str) -> list[str]:
        """Return the list that the program shows, without its first and last line."""
        done = self.run(name, *options)
        assert done.code == 0, done.err
        _, *lines, last = done.out.splitlines()
        assert last.startswith("To change it, ")
        return lines

    def made(self) -> WordDocument:
        return Document(str(self.folder / "new.docx"))

    def file(self, name: str = "new.docx") -> dict[str, bytes]:
        with zipfile.ZipFile(self.folder / name) as opened:
            return {one: opened.read(one) for one in opened.namelist()}


def xml(text: str) -> Any:
    """Make an element of a file."""
    return parse_xml(re.sub(r"^<([\w:]+)", rf"<\1 {NAMES}", text))


def run(text: str, look: str = "", *, name: str = "t") -> str:
    look = f"<w:rPr>{look}</w:rPr>" if look else ""
    return f'<w:r>{look}<w:{name} xml:space="preserve">{text}</w:{name}></w:r>'


def add(document: Any, *parts: str, style: str | None = None) -> Any:
    """Add a paragraph that is made of these pieces."""
    paragraph = document.add_paragraph(style=style)
    for one in parts:
        paragraph._p.append(xml(one))
    return paragraph


def field(instruction: str, *shown: str) -> list[str]:
    """Return a text that Word makes by itself."""
    return [
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>',
        run(instruction, name="instrText"),
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>',
        *shown,
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
    ]


def link(document: WordDocument, address: str, *parts: str) -> str:
    kind = RELATIONSHIP_TYPE.HYPERLINK
    number = document.part.relate_to(address, kind, is_external=True)
    return f'<w:hyperlink r:id="{number}">{"".join(parts)}</w:hyperlink>'


def notes(document: WordDocument, kind: str, texts: dict[int, str]) -> None:
    """Add footnotes or endnotes. The library does not know them."""
    inside = "".join(
        f'<w:{kind} w:id="{number}"><w:p>{run(text)}</w:p></w:{kind}>'
        for number, text in texts.items()
    )
    office = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    content = f"<w:{kind}s {nsdecls('w')}>{inside}</w:{kind}s>".encode()
    name = PackURI(f"/word/{kind}s.xml")
    part = Part(name, f"{office}.{kind}s+xml", content, document.part.package)
    kinds = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    document.part.relate_to(part, f"{kinds}/{kind}s")


def note(kind: str, number: int) -> str:
    return f'<w:r><w:{kind}Reference w:id="{number}"/></w:r>'


def comment(document: WordDocument, number: int, text: str) -> None:
    one = f'<w:comment w:id="{number}" w:author="A"><w:p>{run(text)}</w:p></w:comment>'
    document.part._comments_part.element.append(xml(one))


def box(text: str) -> str:
    """Return a text box, once for a newer Word and once for an older one."""
    inside = f"<w:txbxContent><w:p>{run(text[:3])}{run(text[3:])}</w:p></w:txbxContent>"
    kind = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
    return (
        '<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:inline>'
        '<wp:docPr id="7" name="Box"/><a:graphic>'
        f'<a:graphicData uri="{kind}"><wps:wsp><wps:txbx>{inside}</wps:txbx></wps:wsp>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></mc:Choice>"
        f"<mc:Fallback><w:pict><v:shape><v:textbox>{inside}</v:textbox></v:shape>"
        "</w:pict></mc:Fallback></mc:AlternateContent></w:r>"
    )


def control(*blocks: str) -> str:
    """Return a control that holds whole blocks."""
    inside = "".join(blocks)
    return f"<w:sdt><w:sdtPr/><w:sdtContent>{inside}</w:sdtContent></w:sdt>"


def picture(width: int = 40, height: int = 20, colour: int = 0) -> bytes:
    def part(kind: bytes, content: bytes) -> bytes:
        check = zlib.crc32(kind + content).to_bytes(4, "big")
        return len(content).to_bytes(4, "big") + kind + content + check

    size = width.to_bytes(4, "big") + height.to_bytes(4, "big")
    lines = zlib.compress((b"\0" + bytes([colour]) * 3 * width) * height)
    head = part(b"IHDR", size + bytes((8, 2, 0, 0, 0)))
    return b"\x89PNG\r\n\x1a\n" + head + part(b"IDAT", lines) + part(b"IEND", b"")


def looks(paragraph: Any) -> list[tuple[str, bool, bool]]:
    """Return the runs of a paragraph: text, bold and italic."""
    return [(one.text, bool(one.bold), bool(one.italic)) for one in paragraph.runs]


def by_text(document: WordDocument) -> dict[str, Any]:
    return {one.text: one for one in document.paragraphs}


def report() -> WordDocument:
    """Return a document as a person made it, with a look that they set by hand."""
    document = Document()
    document.sections[0].header.paragraphs[0].text = "Example Ltd, parking"
    document.add_paragraph("Parking fees", style="Title")
    document.add_heading("Summary", 1)
    fees = document.add_paragraph()
    for text, bold in (
        *(("The fe", False), ("e is ", False), ("100 ", True), ("EUR", True)),
        (" for each place of Example Ltd.", False),
    ):
        fees.add_run(text).bold = bold or None
    more = document.add_paragraph("Example Ltd wants it in advance.")
    for paragraph in (fees, more):
        paragraph.paragraph_format.space_after = Pt(6)
        for one in paragraph.runs:
            one.font.name, one.font.size = "Arial", Pt(10)
    document.add_heading("Costs", 1)
    table = document.add_table(rows=0, cols=3, style="Light Grid Accent 1")
    for texts in (
        ("Month", "Places", "Euro"),
        ("October", "10", "1000"),
        ("November", "12", "1200"),
    ):
        for cell, text in zip(table.add_row().cells, texts, strict=True):
            cell.text = text
    document.add_paragraph()
    document.add_heading("Risks", 1)
    document.add_paragraph("Nobody parks.")
    document.add_heading("Weather", 2)
    document.add_paragraph("It snows.")
    document.add_heading("End", 1)
    document.add_paragraph("Yours")
    return document


def full() -> WordDocument:
    """Return a report with a picture, a remark, a note and things nobody lists."""
    document = report()
    document.sections[0].footer.paragraphs[0]._p.append(xml(run("Page ")))
    document.add_picture(BytesIO(picture()), width=Cm(3))
    add(document, run("With a note"), note("footnote", 2), run(" and a remark"))
    document.paragraphs[-1]._p.append(xml(note("comment", 4)))
    notes(document, "footnote", {2: "The rules of 2025."})
    comment(document, 4, "Is that so?")
    add(document, "<m:oMath><m:r><m:t>a+b</m:t></m:r></m:oMath>", run(" is it"))
    return document


def many_levels(document: WordDocument, *signs: str, kind: int = 77) -> str:
    """Add the rules of one list with several levels. Return its number."""
    rules = document.part.numbering_part.element
    levels = "".join(
        f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{sign}"/>'
        f'<w:lvlText w:val="{"-" if sign == "bullet" else f"%{level + 1}."}"/>'
        f'<w:pPr><w:ind w:left="{(level + 1) * 500}" w:hanging="300"/></w:pPr></w:lvl>'
        for level, sign in enumerate(signs)
    )
    about = f'<w:abstractNum w:abstractNumId="{kind}">{levels}</w:abstractNum>'
    rules.insert(0, xml(about))
    return str(rules.add_num(kind).numId)


def item(document: WordDocument, number: str, level: int, text: str) -> None:
    add(document, run(text))
    place: Any = document.paragraphs[-1]._p.get_or_add_pPr().get_or_add_numPr()
    place.get_or_add_ilvl().val, place.get_or_add_numId().val = level, int(number)


def places(document: WordDocument) -> dict[str, tuple[int, int]]:
    """Return the list and the level of each item that names them itself."""
    found: Iterator[tuple[str, Any]] = (
        (one.text, one._p.pPr) for one in document.paragraphs
    )
    return {
        text: (look.numPr.numId.val, look.numPr.ilvl.val)
        for text, look in found
        if look is not None and look.numPr is not None
    }


def sections(*, is_apart: bool = False) -> WordDocument:
    """Return a document of three sections with headers and pages of their own."""
    document = Document()
    document.sections[0].header.paragraphs[0].text = "Head 1"
    document.add_paragraph("One")
    document.add_paragraph("End of one")
    document.add_section(WD_SECTION.NEW_PAGE)
    second = document.sections[1]
    second.orientation = WD_ORIENT.LANDSCAPE
    second.page_width, second.page_height = second.page_height, second.page_width
    second.header.is_linked_to_previous = False
    second.header.paragraphs[0].text = "Head 2"
    document.add_paragraph("Two")
    document.add_paragraph("End of two")
    document.add_section(WD_SECTION.NEW_PAGE)
    third = document.sections[2]
    third.orientation = WD_ORIENT.PORTRAIT
    third.page_width, third.page_height = third.page_height, third.page_width
    document.add_paragraph("Three")
    for one in document.paragraphs:
        # The library ends a section with an empty paragraph, Word in its last text.
        if one._p.pPr is not None and not one.text and not is_apart:
            before = one._p.getprevious()
            before.append(one._p.pPr)
            before.insert(0, before[-1])
            one._p.getparent().remove(one._p)
    return document


@dataclass(frozen=True)
class Line:
    """An entry of a table of contents, and the name of the place that it points to."""

    level: int
    words: str
    page: int
    name: str
    number: str = ""


@dataclass(frozen=True)
class Form:
    """How a program writes a table of contents."""

    is_link: bool = True
    is_boxed: bool = False
    # The end of the field stands in the last entry, and not behind it.
    ends_inside: bool = False
    takes: str = ' TOC \\o "1-3" \\h \\z \\u '

    def lines(self, *lines: Line) -> list[str]:
        """Return the paragraphs of the table."""
        *head, end = field(self.takes)
        entries = [self._entry(one) for one in lines]
        entries[0] = [*head, *entries[0]]
        looks = [f'<w:pPr><w:pStyle w:val="TOC{one.level}"/></w:pPr>' for one in lines]
        if self.ends_inside:
            entries[-1].append(end)
        else:
            entries.append([end])
            looks.append("")
        return [
            f"<w:p>{look}{''.join(parts)}</w:p>"
            for look, parts in zip(looks, entries, strict=True)
        ]

    def _entry(self, line: Line) -> list[str]:
        page = field(f" PAGEREF {line.name} \\h ", run(str(line.page)))
        look = '<w:rStyle w:val="Hyperlink"/>' if self.is_link else "<w:noProof/>"
        tab = "<w:r><w:tab/></w:r>"
        number = [run(line.number, look), tab] if line.number else []
        parts = [*number, run(line.words, look), tab, *page]
        if not self.is_link:
            return parts
        link = f'<w:hyperlink w:anchor="{line.name}" w:history="1">'
        return [f"{link}{''.join(parts)}</w:hyperlink>"]


# The table of the plan below, as it stands there.
PLAN = (
    Line(1, "Goal", 1, "_Toc249536150"),
    Line(1, "Scope", 2, "_Toc249536151"),
    Line(2, "Barrier", 3, "_Toc249536152"),
    Line(1, "Costs", 4, "_Toc249536153"),
)


def plan(form: Form, lines: tuple[Line, ...] = PLAN, levels: int = 3) -> WordDocument:
    """Return a document with a table of contents and the chapters that it names."""
    document = Document()
    for level in range(1, levels + 1):
        style = document.styles.add_style(f"toc {level}", WD_STYLE_TYPE.PARAGRAPH)
        style.element.set(qn("w:styleId"), f"TOC{level}")
    document.add_paragraph("A plan", style="Title")
    body = document.element.body
    paragraphs = form.lines(*lines)
    for one in [control(*paragraphs)] if form.is_boxed else paragraphs:
        body.insert(len(body) - 1, xml(one))
    for number, line in enumerate(PLAN, 5):
        heading = document.add_heading(line.words, line.level)._p
        begin = f'<w:bookmarkStart w:id="{number}" w:name="{line.name}"/>'
        heading.insert(1, xml(begin))
        heading.append(xml(f'<w:bookmarkEnd w:id="{number}"/>'))
        document.add_paragraph(f"On {line.words.lower()}.")
    return document


def number_headings(document: WordDocument, *signs: str) -> None:
    """Let Word count the headings, with a sign such as "decimal" for each level."""
    number = many_levels(document, *signs)
    for level in range(len(signs)):
        look = document.styles[f"Heading {level + 1}"].element.get_or_add_pPr()
        place = look.get_or_add_numPr()
        place.get_or_add_ilvl().val, place.get_or_add_numId().val = level, int(number)


def contents(document: WordDocument) -> list[str]:
    """Return the paragraphs of the table of contents as they stand in the file."""
    found, depth = [], 0
    for one in document.element.body.iter(qn("w:p")):
        signs = [each.get(qn("w:fldCharType")) for each in one.iter(qn("w:fldChar"))]
        if depth or "begin" in signs:
            found.append(canonicalize(one.xml))
        depth += signs.count("begin") - signs.count("end")
    return found


def as_stored(*paragraphs: str) -> list[str]:
    """Return paragraphs in the form in which ``contents`` gives them."""
    return [canonicalize(xml(one).xml) for one in paragraphs]
