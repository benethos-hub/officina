"""Make a Word document from a text in Markdown.

It knows the part of Markdown that the instructions of the skill list. What it does not
understand goes into the document as text, and a line of the output names it. It needs
the library python-docx and reads nothing from the network.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote

from docx import Document
from docx.document import Document as WordDocument
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.image.exceptions import UnrecognizedImageError
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Emu, Pt, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph

FONT, FIXED_FONT = "Calibri", "Consolas"
DARK = RGBColor(0x1F, 0x2A, 0x37)
MARGIN = Cm(2.5)
TEXT_WIDTH = Cm(21.0 - 5.0)
# The caption still fits below on the same page.
TALLEST_PICTURE = Cm(21.0)
DEEPEST_LIST = 3
# A language alone does not say which spelling Word checks.
LANGUAGES = {"en": "en-US", "da": "da-DK", "sv": "sv-SE", "cs": "cs-CZ", "el": "el-GR"}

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
class OpenList:
    """A list whose items still come."""

    indent: int
    numbered: bool
    # Its number among the lists of the document, which Word counts by.
    number: int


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


class Lists:
    """Counts the lists of a document. Word knows a list by its number."""

    def __init__(self, document: WordDocument) -> None:
        self._all = document.part.numbering_part.element
        self._signs = self._kind([("bullet", sign) for sign in "•–•"])
        self._numbers = self._kind(
            [("decimal", "%1."), ("lowerLetter", "%2."), ("lowerRoman", "%3.")]
        )
        self._bullets = self._all.add_num(self._signs).numId

    def begin(self, level: int, first: int | None) -> int:
        """Return the number of a new list. A numbered one begins with ``first``."""
        if first is None:
            return self._bullets
        new = self._all.add_num(self._numbers)
        new.add_lvlOverride(ilvl=level).add_startOverride(first)
        return new.numId

    def _kind(self, levels: Sequence[tuple[str, str]]) -> int:
        known = self._all.findall(qn("w:abstractNum"))
        number = 1 + max(
            (int(one.get(qn("w:abstractNumId"))) for one in known), default=0
        )
        inside = "".join(
            f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{form}"/>'
            f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/><w:pPr>'
            f'<w:ind w:left="{425 * (level + 1)}" w:hanging="340"/></w:pPr></w:lvl>'
            for level, (form, text) in enumerate(levels)
        )
        kind = parse_xml(
            f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{number}">'
            f'<w:multiLevelType w:val="hybridMultilevel"/>{inside}</w:abstractNum>'
        )
        # Word reads the kinds before the lists that name them.
        first = self._all.find(qn("w:num"))
        if first is None:
            self._all.append(kind)
        else:
            first.addprevious(kind)
        return number


class Maker:
    """Goes through the lines of a text and adds each block to the document."""

    def __init__(self, document: WordDocument, lines: list[str], folder: Path) -> None:
        self.outline = Outline()
        self._document = document
        self._lines = lines
        # Where the path of a picture begins.
        self._folder = folder
        self._at = 0
        # The line where the block at hand begins, counted from 1.
        self._here = 1
        self._lists = Lists(document)
        self._open: list[OpenList] = []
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
        if self._here > 1:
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
            shape = paragraph.add_run().add_picture(str(file), width=TEXT_WIDTH)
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
        widths = _widths([head, *rows])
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


def _widths(rows: list[list[str]]) -> list[Emu]:
    """Share the width of the page out by the longest text of each column."""
    sizes = [min(max(map(len, column)), 45) + 4 for column in zip(*rows, strict=True)]
    return [Emu(int(TEXT_WIDTH * size / sum(sizes))) for size in sizes]


def _new_document(title: str | None, language: str) -> WordDocument:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.left_margin = section.right_margin = MARGIN
    section.top_margin = section.bottom_margin = MARGIN
    _set_styles(document)
    _set_language(document, language)
    foot = section.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    page = f'<w:fldSimple {nsdecls("w")} w:instr="PAGE"><w:r><w:t>1</w:t></w:r>'
    foot._p.append(parse_xml(f"{page}</w:fldSimple>"))
    about = document.core_properties
    about.author = about.comments = ""
    about.title, about.language = title or "", language
    about.created = about.modified = datetime.now(UTC)
    if title is not None:
        document.add_paragraph(title, style="Title")
    return document


def _set_styles(document: WordDocument) -> None:
    styles = document.styles
    styles["Normal"].font.size = Pt(11)
    styles["Normal"].paragraph_format.space_after = Pt(8)
    styles["Normal"].paragraph_format.line_spacing = 1.1
    for name, size in (
        ("Title", 24),
        *(("Heading 1", 17), ("Heading 2", 14), ("Heading 3", 12), ("Heading 4", 11)),
    ):
        styles[name].font.size, styles[name].font.color.rgb = Pt(size), DARK
    styles["Caption"].font.size = Pt(9)
    styles["Caption"].font.color.rgb = DARK
    styles["Caption"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    styles["Quote"].paragraph_format.left_indent = Cm(1)
    styles["List Paragraph"].paragraph_format.space_after = Pt(3)
    in_table = styles.add_style("Table Text", WD_STYLE_TYPE.PARAGRAPH)
    in_table.base_style = styles["Normal"]
    in_table.font.size = Pt(10)
    in_table.paragraph_format.space_before = Pt(2)
    in_table.paragraph_format.space_after = Pt(2)
    block = styles.add_style("Code Block", WD_STYLE_TYPE.PARAGRAPH)
    block.base_style = styles["Normal"]
    block.font.size = Pt(9)
    shade = f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="F3F4F6"/>'
    block.element.get_or_add_pPr().append(parse_xml(shade))
    # The form of the file wants the spacing behind the shade.
    block.paragraph_format.line_spacing = 1.0
    styles.add_style("Code Text", WD_STYLE_TYPE.CHARACTER).font.size = Pt(10)
    for name in ("Normal", "Title", *(f"Heading {level}" for level in range(1, 5))):
        _set_font(styles[name].element, FONT)
    for name in ("Code Block", "Code Text"):
        _set_font(styles[name].element, FIXED_FONT)


def _set_font(style: object, name: str) -> None:
    fonts = style.get_or_add_rPr().get_or_add_rFonts()  # type: ignore[attr-defined]
    # The template names a font of the theme, which would come before this one.
    fonts.attrib.clear()
    for part in ("ascii", "hAnsi", "cs", "eastAsia"):
        fonts.set(qn(f"w:{part}"), name)


def _set_language(document: WordDocument, language: str) -> None:
    for one in document.styles.element.iter(qn("w:lang")):
        one.set(qn("w:val"), language)


def _full_language(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", name):
        raise CannotMakeError(f"{name} is no language. Write it as de or as en-GB.")
    first, _, rest = name.partition("-")
    first = first.lower()
    if rest:
        return f"{first}-{rest}"
    return LANGUAGES.get(first, f"{first}-{first.upper()}")


def make_document(source: Path, target: Path, title: str | None, language: str) -> str:
    """Make the document and return what it holds."""
    if target.suffix.lower() != ".docx":
        raise CannotMakeError(
            f"The name of the document does not end in .docx: {target}"
        )
    if not source.is_file():
        raise CannotMakeError(f"There is no file {source}.")
    try:
        text = source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise CannotMakeError(f"{source} is no text in UTF-8.") from None
    lines = [CONTROL.sub("\ufffd", one).expandtabs(4) for one in text.split("\n")]
    clean = None if title is None else CONTROL.sub("\ufffd", title)
    document = _new_document(clean, _full_language(language))
    maker = Maker(document, lines, source.parent)
    maker.make()
    try:
        document.save(str(target))
    except OSError as error:
        why = error.strerror or type(error).__name__
        raise CannotMakeError(f"{target} cannot be written: {why}.") from None
    return "\n".join([f"Made {target}", *maker.outline.lines()])


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make a Word document from Markdown.")
    parser.add_argument("source", type=Path, help="the text in Markdown")
    parser.add_argument("target", type=Path, help="the document, which ends in .docx")
    parser.add_argument("--title", help="stands above the text and in the properties")
    parser.add_argument("--language", default="en", help="for the spelling, such as de")
    given = parser.parse_args(arguments)
    try:
        print(make_document(given.source, given.target, given.title, given.language))
    except CannotMakeError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
