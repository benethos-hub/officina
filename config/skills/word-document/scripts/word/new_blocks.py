"""New blocks for a document that exists. They look like those that it has.

A text in Markdown first becomes blocks in a document that the program makes. Then each
block gets the look of one like it: a heading that of a heading of its level, a plain
paragraph that of most of the text around it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterator, Sequence
from copy import deepcopy
from io import BytesIO
from typing import Final

from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Twips

from word.drafts import Draft
from word.gaps import Gaps
from word.looks import LOOK, Look, drop, look_of, look_with, put_in, setting
from word.new_lists import NewLists
from word.new_styles import NewStyles
from word.new_tables import plain_row, rows_like, table_like
from word.opened import Block, OpenedDocument
from word.reader import PARAGRAPH, TABLE, Table, value
from word.texts import FORMAT, LINK, RUN, Element

# How many plain paragraphs around a place say how the text looks there.
_NEAR: Final = 12
# The styles of the program that a document can lack, by what a draft names them.
_STYLES: Final = {"Caption": "Caption", "Quote": "Quote", "CodeBlock": "Code Block"}
_DRAWING: Final = qn("w:drawing")


class Dresser:
    """Makes the blocks of drafts and new rows fit for a document."""

    def __init__(self, opened: OpenedDocument, gone: Collection[int] = ()) -> None:
        self._opened = opened
        # The blocks that another change removes.
        self._gone = gone
        self._part = opened.document.part
        self._styles, self._lists = NewStyles(opened), NewLists(opened)
        self._gaps = Gaps(opened)
        self._next_id = self._part.next_id
        self._after = 0
        self._like: Block | None = None

    @property
    def notes(self) -> list[str]:
        """Say what the person who asked should know."""
        return self._styles.notes

    def dressed(self, draft: Draft, after: int, like: Block | None) -> list[Element]:
        """Return the blocks of a draft for the place behind a block.

        A plain paragraph and an item get the look of ``like`` when it is given.
        """
        self._after, self._like = after, like
        self._lists.join(draft, after, like)
        blocks = draft.blocks
        stays = (one for one in self._opened.blocks[after:] if self._stays(one))
        behind = next(stays, None)
        if behind is not None and behind.kind == "empty" and len(blocks) > 1:
            # A table keeps its distance from the text with an empty paragraph.
            blocks = blocks if len(blocks[-1].findall(RUN)) else blocks[:-1]
        for one in blocks:
            self._take_over(draft, one)
        kinds = [draft.kind(one) for one in blocks]
        made = [
            self._table(one) if one.tag == TABLE else self._paragraph(draft, one)
            for one in blocks
        ]
        return list(self._apart(made, kinds, behind))

    def _apart(
        self, made: Sequence[Element], kinds: Sequence[str], behind: Block | None
    ) -> Iterator[Element]:
        """Return new blocks with empty paragraphs where the document has such."""
        front = [one for one in self._opened.blocks[: self._after] if self._stays(one)]
        above, last = self._kind(front[-1] if front else None), self._kind(behind)
        for block, kind in zip([*made, None], [*kinds, last], strict=True):
            gap = None
            if "empty" not in (above, kind):
                gap = self._gaps.between(above, kind, self._after)
            yield from (one for one in (gap, block) if one is not None)
            above = kind

    def _kind(self, block: Block | None) -> str:
        return "empty" if block is None or self._opened.is_blank(block) else block.kind

    def rows(
        self, table: Table, after: int, texts: Sequence[Sequence[str]]
    ) -> list[Element]:
        """Return new rows for the place behind a row of a table."""
        return rows_like(table, after, texts, self._dress)

    def _stays(self, block: Block) -> bool:
        return block.number not in self._gone

    def _paragraph(self, draft: Draft, made: Element) -> Element:
        style, item = draft.style(made), draft.item(made)
        if next(made.iter(_DRAWING), None) is not None:
            return self._picture(made)
        if style.startswith("Heading"):
            look = self._heading_look(int(style[-1]))
        elif style in _STYLES:
            look = self._look_in_style(_STYLES[style])
        elif item is not None:
            look = self._lists.look(made, item, self._look_around())
        elif draft.is_in_list(made):
            look = self._lists.look_below(self._look_around())
        else:
            look = self._text_look()
        return self._dress(made, look)

    def _dress(self, made: Element, look: Look, keeps: Sequence[str] = ()) -> Element:
        """Give a paragraph a look, but for the settings that ``keeps`` names."""
        own = made.find(LOOK)
        new = look_with() if look.paragraph is None else deepcopy(look.paragraph)
        if own is not None:
            made.remove(own)
            put_in(new, *(one for name in keeps for one in own.findall(qn(name))))
        if len(new):
            made.insert(0, new)
        for run in made.iter(RUN):
            self._dress_run(run, look.letters)
        return made

    def _dress_run(self, run: Element, letters: Element | None) -> None:
        own = run.find(FORMAT)
        new = OxmlElement("w:rPr") if letters is None else deepcopy(letters)
        if own is not None:
            run.remove(own)
            if value([own], "w:rStyle") == "CodeText":
                put_in(own, setting("w:rStyle", self._styles.id_of("Code Text")))
                drop(new, "rFonts")
            in_link = next(run.iterancestors(LINK), None) is not None
            if in_link and self._styles.has("Hyperlink"):
                drop(own, "color", "u")
                put_in(own, setting("w:rStyle", self._styles.id_of("Hyperlink")))
            put_in(new, *own)
        if len(new):
            run.insert(0, new)

    def _take_over(self, draft: Draft, made: Element) -> None:
        """Bring the addresses of the links and the pictures into the document."""
        relation, embed = qn("r:id"), qn("r:embed")
        source = draft.document.part
        for link in made.iter(LINK):
            address = source.rels[link.get(relation)].target_ref
            kind = RELATIONSHIP_TYPE.HYPERLINK
            link.set(relation, self._part.relate_to(address, kind, is_external=True))
        for picture in made.iter(qn("a:blip")):
            content = source.related_parts[picture.get(embed)].blob
            name, _ = self._part.get_or_add_image(BytesIO(content))
            picture.set(embed, name)
        for about in made.iter(qn("wp:docPr")):
            about.set("id", str(self._next_id))
            self._next_id += 1

    # The looks.

    def _text_look(self) -> Look:
        if self._like is not None:
            return look_of(self._like.texts[0])
        return self._look_around()

    def _look_around(self) -> Look:
        """Return the look of most of the plain text around the place."""
        plain = [
            block
            for block in self._opened.blocks
            if block.kind == "text"
            and any(map(str.isalnum, block.texts[0].raw))
            and self._opened.field_around(block.number) is None
        ]
        plain.sort(key=lambda one: abs(one.number - self._after))
        weights: Counter[tuple[bytes, ...]] = Counter()
        looks: dict[tuple[bytes, ...], Look] = {}
        for block in plain[:_NEAR]:
            look = look_of(block.texts[0])
            looks.setdefault(look.key, look)
            weights[look.key] += len(block.texts[0].raw)
        return looks[weights.most_common(1)[0][0]] if weights else Look()

    def _heading_look(self, level: int) -> Look:
        nearest, near = self._opened.nearest, self._after
        there = nearest(near, lambda one: (one.kind, one.level) == ("heading", level))
        if there is not None:
            # Each chapter can begin on a new page.
            return look_of(there.texts[0], "pageBreakBefore")
        other = nearest(near, lambda one: one.kind == "heading")
        like = self._look_around() if other is None else look_of(other.texts[0])
        return self._styled(f"Heading {level}", like)

    def _look_in_style(self, name: str) -> Look:
        """Return the look of a block with this style, or that of the style alone."""
        names = self._opened.styles.names
        there = self._opened.nearest(
            self._after, lambda one: name.lower() in names(one.element)[:1]
        )
        if there is not None:
            return look_of(there.texts[0])
        is_code = name == "Code Block"
        return self._styled(name, Look() if is_code else self._look_around())

    def _styled(self, name: str, like: Look) -> Look:
        """Return the look of a style, with the font that a person set by hand."""
        style = setting("w:pStyle", self._styles.id_of(name))
        fonts = None if like.letters is None else like.letters.find(qn("w:rFonts"))
        letters = None
        if fonts is not None:
            letters = OxmlElement("w:rPr")
            letters.append(deepcopy(fonts))
        return Look(look_with(style), letters)

    # Pictures and tables.

    def _picture(self, made: Element) -> Element:
        def is_picture(block: Block) -> bool:
            if block.kind != "text":
                return False
            words = self._opened.marks.shown(block.texts[0].raw).strip()
            return words.startswith("[Picture") and words.endswith("]")

        there = self._opened.nearest(self._after, is_picture)
        if there is not None:
            return self._dress(made, look_of(there.texts[0]), ("w:keepNext",))
        return self._dress(made, Look(), ("w:keepNext", "w:jc"))

    def _table(self, made: Element) -> Element:
        like = self._opened.nearest(
            self._after, lambda one: plain_row(one.table) is not None
        )
        if like is not None and like.table is not None:
            width = self._opened.text_width(self._after)
            return table_like(made, like.table, int(width / Twips(1)), self._dress)
        style = made.find(f"{qn('w:tblPr')}/{qn('w:tblStyle')}")
        style.set(qn("w:val"), self._styles.id_of("Table Grid"))
        around = self._look_around()
        looks = [setting("w:spacing", before="40", after="40")]
        if around.paragraph is not None:
            looks += around.paragraph.findall(qn("w:pStyle"))
        look = Look(look_with(*looks), around.letters)
        for paragraph in list(made.iter(PARAGRAPH)):
            self._dress(paragraph, look, ("w:jc",))
        return made
