"""A new document without a text, with the look that the skill gives."""

from __future__ import annotations

from datetime import UTC, datetime

from docx import Document
from docx.document import Document as WordDocument
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

FONT, FIXED_FONT = "Calibri", "Consolas"
DARK = RGBColor(0x1F, 0x2A, 0x37)
MARGIN = Cm(2.5)


def new_document(title: str | None, language: str) -> WordDocument:
    """Return a document with its page, its styles and the number of the page."""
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
