"""Turn a text in Markdown into the blocks of a Word document.

It knows the part of Markdown that the instructions of the skill list. What it does not
understand goes into the document as text, and a line of the output names it. It needs
the library python-docx and reads nothing from the network.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from docx.document import Document as WordDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.image.exceptions import UnrecognizedImageError
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Emu, Length, Pt, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph

from word.lists import DEEPEST_LIST, Lists, OpenList

# The page of a new document without its margins.
TEXT_WIDTH = Cm(21.0 - 5.0)
# The caption still fits below on the same page.
TALLEST_PICTURE = Cm(21.0)

HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
NEW_PAGE = re.compile(r"^ {0,3}([-*_])(?: *\1){2,} *$")
FENCE = re.compile(r"^ *(`{3,}|~{3,})[^`]*$")
QUOTE = re.compile(r"^ {0,3}> ?(.*)$")
ITEM = re.compile(r"^( *)(?:[-*+]|(\d{1,9})[.)]) +(\S.*)$")
PICTURE = re.compile(r'^ *!\[([^\]]*)\]\((<[^>]+>|[^\s)]+)(?:\s+"[^"]*")?\) *$')
BELOW_HEAD = re.compile(r"^ *\|? *:?-+:? *(?:\| *:?-+:? *)*\|? *$")
# Where a link by name leads: "[name]: address" in a line of its own.
NAMED_ADDRESS = re.compile(r"^ {0,3}\[[^\[\]^]+\]: *\S+(?: +[\"'(].*)?$", re.MULTILINE)
CELL_END = re.compile(r"(?<!\\)\|")
# What a file cannot hold: the characters without a sign of their own.
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

INLINE = re.compile(
    r"""
    \\(?P<escaped>[!-/:-@\[-`{-~])
    | (?P<ticks>`+)(?P<code>.+?)(?<!`)(?P=ticks)(?!`)
    | (?P<image>!\[[^\]]*\]\([^)]*\))
    | \[(?P<words>(?:[^\[\]\\]|\\.)+)\]
      \((?P<address><[^>]*>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+"[^"]*")?\)
    | <(?P<plain_address>(?:https?://|mailto:)[^\s<>]+)>
    | (?P<comment><!--(?:.*?-->)?)
    | (?P<by_name>(?<!\w)\[[^\[\]]+\]\[[^\[\]]*\])
    | (?P<unknown></?[A-Za-z][^<>]*>|\[\^[^\]\s]+\]|~~(?=\S).+?(?<=\S)~~)
    | \*\*\*(?=\S)(?P<both>.+?)(?<=\S)\*\*\*
    | (?:\*\*(?=\S)(?P<bold>.+?)(?<=\S)\*\*(?!\*)
        | (?<!\w)__(?=\S)(?P<bold_too>.+?)(?<=\S)__(?!\w))
    | (?:\*(?=[^\s*])(?P<italic>.+?)(?<=[^\s*])\*(?!\*)
        | (?<!\w)_(?=[^\s_])(?P<italic_too>.+?)(?<=[^\s_])_(?!\w))
    """,
    re.VERBOSE | re.DOTALL,
)


class CannotMakeError(Exception):
    """The document cannot be made. The text says why."""


@dataclass
class Outline:
    """What the document holds, for the one who asked for it."""

    headings: list[tuple[int, str]] = field(default_factory=list)
    tables: list[tuple[int, int, str]] = field(default_factory=list)
    pictures: list[str] = field(default_factory=list)
    left: list[tuple[int, str]] = field(default_factory=list)

    def lines(self) -> list[str]:
        lines = [f"Headings: {len(self.headings)}"]
        lines += [f"{'  ' * level}{level} {text}" for level, text in self.headings]
        lines.append(f"Tables: {len(self.tables)}")
        lines += [
            f"  {rows} rows below the head, {columns} columns: {head}"
            for rows, columns, head in self.tables
        ]
        lines.append(f"Pictures: {len(self.pictures)}")
        lines += [f"  {one}" for one in self.pictures]
        lines += [f"Left as text, line {line}: {what}" for line, what in self.left]
        return lines


class Maker:
    """Goes through the lines of a text and adds each block to the document."""

    def __init__(
        self,
        document: WordDocument,
        text: str,
        folder: Path,
        width: Length = TEXT_WIDTH,
        *,
        is_whole: bool = True,
        in_list: bool | None = None,
    ) -> None:
        """Take in a text.

        ``is_whole`` says that nothing stands in front of it. When it goes on from an
        item, ``in_list`` says whether that one is numbered.
        """
        self.outline = Outline()
        self._document = document
        self._lines = [
            CONTROL.sub("\ufffd", one).expandtabs(4) for one in text.split("\n")
        ]
        # Where the path of a picture begins.
        self._folder = folder
        # How wide a picture and a table are.
        self._width = width
        self._is_whole = is_whole
        self._at = 0
        # The line where the block at hand begins, counted from 1.
        self._here = 1
        self._lists = Lists(document)
        self._open: list[OpenList] = []
        if in_list is not None:
            self._begin_list(0, 1 if in_list else None)
        self._blocks: list[tuple[re.Pattern[str], Callable[[re.Match[str]], None]]] = [
            (FENCE, self._code),
            (HEADING, self._heading),
            (NEW_PAGE, self._new_page),
            (QUOTE, self._quote),
            (PICTURE, self._picture),
            (ITEM, self._item),
        ]

    def make(self) -> None:
        while self._at < len(self._lines):
            line = self._lines[self._at]
            self._here = self._at + 1
            if not line.strip():
                self._at += 1
                continue
            if not line.startswith("  ") and not ITEM.match(line):
                self._open = []
            if self._begins_table(self._at):
                self._table()
                continue
            for pattern, add in self._blocks:
                if found := pattern.match(line):
                    self._at += 1
                    add(found)
                    break
            else:
                self._paragraph()

    # The blocks. Each begins behind its first line and ends in front of the next block.

    def _heading(self, found: re.Match[str]) -> None:
        level = len(found[1])
        if level > 4:
            self._left(f"a heading of level {level}")
            self._write(self._document.add_paragraph(), found[0].strip())
            return
        paragraph = self._document.add_paragraph(style=f"Heading {level}")
        self._write(paragraph, found[2])
        self.outline.headings.append((level, paragraph.text))

    def _new_page(self, _: re.Match[str]) -> None:
        # In front of everything it would leave an empty page.
        if self._here > 1 or not self._is_whole:
            self._document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def _code(self, found: re.Match[str]) -> None:
        mark, begin = found[1], self._at
        ends = re.compile(rf"^ *{re.escape(mark[0])}{{{len(mark)},}} *$")
        while self._at < len(self._lines) and not ends.match(self._lines[self._at]):
            self._at += 1
        lines = self._lines[begin : self._at]
        if self._at == len(self._lines):
            self._left("a block of code without an end")
        self._at += 1
        paragraph = self._document.add_paragraph(style="Code Block")
        paragraph.add_run("\n".join(lines))

    def _quote(self, found: re.Match[str]) -> None:
        lines = [found[1]]
        while self._at < len(self._lines):
            more = QUOTE.match(self._lines[self._at])
            if more is None:
                break
            lines.append(more[1])
            self._at += 1
        for number, part in enumerate("\n".join(lines).split("\n\n")):
            if not part.strip():
                continue
            if number == 0 and any(one.match(part) for one in (HEADING, ITEM, QUOTE)):
                self._left("what stands in a quotation beside plain text")
            self._write(self._document.add_paragraph(style="Quote"), part)

    def _picture(self, found: re.Match[str]) -> None:
        caption, name = found[1], found[2].strip("<>")
        if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]+:|//", name):
            raise CannotMakeError(
                f"The picture in line {self._here} has an address and not the path of a"
                " file. Nothing is fetched from the network."
            )
        file = self._folder / name
        if not file.is_file():
            file = self._folder / unquote(name)
        if not file.is_file():
            raise CannotMakeError(f"There is no picture {name}, line {self._here}.")
        paragraph = self._document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        try:
            shape = paragraph.add_run().add_picture(str(file), width=self._width)
        except (UnrecognizedImageError, OSError, ValueError, ZeroDivisionError):
            raise CannotMakeError(
                f"The picture {name}, line {self._here}, cannot be read. A Word"
                " document takes PNG, JPEG, GIF, BMP and TIFF."
            ) from None
        if shape.height > TALLEST_PICTURE:
            shape.width = Emu(int(shape.width * TALLEST_PICTURE / shape.height))
            shape.height = TALLEST_PICTURE
        if caption:
            paragraph.paragraph_format.keep_with_next = True
            self._write(self._document.add_paragraph(style="Caption"), caption)
        self.outline.pictures.append(f"{name}: {caption}" if caption else name)

    def _item(self, found: re.Match[str]) -> None:
        indent = len(found[1])
        first = None if found[2] is None else int(found[2])
        while self._open and indent < self._open[-1].indent:
            self._open.pop()
        if self._open and indent < self._open[-1].indent + 2:
            if self._open[-1].numbered != (first is not None):
                # A list of the other kind takes its place.
                self._open.pop()
                self._begin_list(indent, first)
        else:
            self._begin_list(indent, first)
        level = min(len(self._open), DEEPEST_LIST) - 1
        if len(self._open) > DEEPEST_LIST:
            self._left(
                f"a list of level {len(self._open)}, now at level {DEEPEST_LIST}"
            )
        paragraph = self._document.add_paragraph(style="List Paragraph")
        told = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        told.get_or_add_ilvl().val = level
        told.get_or_add_numId().val = self._open[-1].number
        self._write(paragraph, "\n".join([found[3], *self._lines_that_go_on()]))

    def _begin_list(self, indent: int, first: int | None) -> None:
        level = min(len(self._open) + 1, DEEPEST_LIST) - 1
        number = self._lists.begin(level, first)
        self._open.append(OpenList(indent, first is not None, number))

    def _paragraph(self) -> None:
        self._at += 1
        lines = [self._lines[self._here - 1], *self._lines_that_go_on()]
        if lines[0].lstrip().startswith("|"):
            self._left("a table without a line of dashes that fits below its head")
        paragraph = self._document.add_paragraph()
        if self._open:
            # It belongs to the item above it.
            paragraph.style = "List Paragraph"
            level = min(len(self._open), DEEPEST_LIST)
            paragraph.paragraph_format.left_indent = Emu(level * Cm(0.75))
        self._write(paragraph, "\n".join(lines))

    def _lines_that_go_on(self) -> list[str]:
        """Take the lines that belong to the text of the block at hand."""
        begin = self._at
        while self._at < len(self._lines) and not self._begins_block(self._at):
            self._at += 1
        return self._lines[begin : self._at]

    def _begins_block(self, at: int) -> bool:
        line = self._lines[at]
        if not line.strip() or self._begins_table(at):
            return True
        item = ITEM.match(line)
        if item is not None and not self._open:
            # A line of a text can begin with a number and a full stop.
            return item[2] in {None, "1"}
        return any(pattern.match(line) for pattern, _ in self._blocks)

    # Tables.

    def _begins_table(self, at: int) -> bool:
        if at + 1 >= len(self._lines) or "|" not in self._lines[at]:
            return False
        below = self._lines[at + 1]
        if "|" not in below or not BELOW_HEAD.match(below):
            return False
        return len(_cells(below)) == len(_cells(self._lines[at]))

    def _table(self) -> None:
        head, sides = _cells(self._lines[self._at]), _cells(self._lines[self._at + 1])
        self._at += 2
        rows: list[list[str]] = []
        while self._at < len(self._lines) and "|" in self._lines[self._at]:
            cells = _cells(self._lines[self._at])
            if len(cells) > len(head):
                self._here = self._at + 1
                self._left("the cells of a row that its table has no column for")
                cells[len(head) - 1 :] = [" | ".join(cells[len(head) - 1 :])]
            rows.append(cells + [""] * (len(head) - len(cells)))
            self._at += 1
        table = self._document.add_table(rows=0, cols=len(head), style="Table Grid")
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        widths = _widths([head, *rows], self._width)
        for column, width in zip(table.columns, widths, strict=True):
            column.width = width
        for number, texts in enumerate([head, *rows]):
            row = table.add_row()
            about = row._tr.get_or_add_trPr()
            about.append(OxmlElement("w:cantSplit"))
            if number == 0:
                # It stands again on each page.
                about.append(OxmlElement("w:tblHeader"))
            for cell, text, side, width in zip(
                row.cells, texts, sides, widths, strict=True
            ):
                cell.width = width
                self._cell(cell, text, side, is_head=number == 0)
        self._document.add_paragraph().paragraph_format.space_after = Pt(2)
        names = " | ".join(cell.text for cell in table.rows[0].cells)
        self.outline.tables.append((len(rows), len(head), names))

    def _cell(self, cell: _Cell, text: str, side: str, *, is_head: bool) -> None:
        paragraph = cell.paragraphs[0]
        paragraph.style = "Table Text"
        if side.endswith(":"):
            middle = side.startswith(":")
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if middle else WD_ALIGN_PARAGRAPH.RIGHT
            )
        if is_head:
            shade = (
                f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="E7ECF1"/>'
            )
            cell._tc.get_or_add_tcPr().append(parse_xml(shade))
        self._write(paragraph, text, bold=is_head)

    # The text inside of a block.

    def _write(self, paragraph: Paragraph, text: str, **form: bool) -> None:
        """Add a text with its bold, italic and fixed parts, its links and breaks."""
        for found in NAMED_ADDRESS.finditer(text):
            self._left(f"the address {found[0].strip()}, which no link uses")
        for number, line in enumerate(re.split(r"(?: {2,}|\\)\n", text)):
            if number:
                paragraph.add_run().add_break()
            self._add(paragraph, re.sub(r"\s*\n\s*", " ", line).strip(), form)

    def _add(self, paragraph: Paragraph, text: str, form: dict[str, bool]) -> None:
        at = 0
        for found in INLINE.finditer(text):
            self._plain(paragraph, text[at : found.start()], form)
            self._formed(paragraph, found, form)
            at = found.end()
        self._plain(paragraph, text[at:], form)

    def _formed(
        self, paragraph: Paragraph, found: re.Match[str], form: dict[str, bool]
    ) -> None:
        part = {name: text for name, text in found.groupdict().items() if text}
        address = part.get("address") or part.get("plain_address")
        if "escaped" in part:
            self._run(paragraph, part["escaped"], form)
        elif "code" in part:
            self._run(paragraph, part["code"].strip(), form | {"fixed": True})
        elif address is not None:
            self._link(paragraph, part.get("words", address), address.strip("<>"), form)
        elif "both" in part:
            self._add(paragraph, part["both"], form | {"bold": True, "italic": True})
        elif bold := part.get("bold") or part.get("bold_too"):
            self._add(paragraph, bold, form | {"bold": True})
        elif italic := part.get("italic") or part.get("italic_too"):
            self._add(paragraph, italic, form | {"italic": True})
        else:
            self._left(_in_words(part, found[0]))
            self._run(paragraph, found[0], form)

    def _plain(self, paragraph: Paragraph, text: str, form: dict[str, bool]) -> None:
        for mark in ("**", "`"):
            if mark in text:
                self._left(f"{mark} without its other half")
        self._run(paragraph, text, form)

    def _run(self, paragraph: Paragraph, text: str, form: dict[str, bool]) -> None:
        if not text:
            return
        run = paragraph.add_run(text)
        run.bold, run.italic = form.get("bold"), form.get("italic")
        if form.get("fixed"):
            run.style = "Code Text"

    def _link(
        self, paragraph: Paragraph, words: str, address: str, form: dict[str, bool]
    ) -> None:
        if not re.match(r"https?://|mailto:", address):
            self._left(f"the link to {address}, which is no address of the web")
            self._add(paragraph, words, form)
            return
        before = len(paragraph._p)
        if words == address:
            self._run(paragraph, words, form)
        else:
            self._add(paragraph, words, form)
        link = OxmlElement("w:hyperlink")
        target = paragraph.part.relate_to(
            address, RELATIONSHIP_TYPE.HYPERLINK, is_external=True
        )
        link.set(qn("r:id"), target)
        for run in list(paragraph._p)[before:]:
            link.append(run)
        for run in link.iter(qn("w:r")):
            look = run.get_or_add_rPr()
            look.get_or_add_color().val = RGBColor(0x05, 0x63, 0xC1)
            look.get_or_add_u().set(qn("w:val"), "single")
        paragraph._p.append(link)

    def _left(self, what: str) -> None:
        if (self._here, what) not in self.outline.left:
            self.outline.left.append((self._here, what))


def _in_words(part: dict[str, str], text: str) -> str:
    """Name a part of a text that goes into the document as it is."""
    if "image" in part:
        return "a picture inside of a text"
    if "comment" in part:
        return "a comment, which the reader sees"
    if "by_name" in part:
        return f"the link {text}, which does not hold its address"
    return text


def _cells(line: str) -> list[str]:
    """Return the cells of a row. A bar with a backslash belongs to its cell."""
    inner = line.strip().removeprefix("|")
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [cell.strip().replace("\\|", "|") for cell in CELL_END.split(inner)]


def _widths(rows: list[list[str]], width: Length) -> list[Emu]:
    """Share the width of the page out by the longest text of each column."""
    sizes = [min(max(map(len, column)), 45) + 4 for column in zip(*rows, strict=True)]
    return [Emu(int(width * size / sum(sizes))) for size in sizes]
