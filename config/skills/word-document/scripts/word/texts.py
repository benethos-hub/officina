"""The text of a paragraph of a Word document, and how words in it change.

Word cuts a text into runs, above all after a person changed it by hand. So a passage is
looked for in the text of the whole paragraph. Only the words that differ are replaced,
and what stays keeps its format.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Final

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

# An element of the file. The library behind it says nothing of its types.
Element = Any

TEXT: Final = qn("w:t")
RUN: Final = qn("w:r")
# Where a field begins, where its result begins, and where it ends.
FIELD_SIGN: Final = qn("w:fldChar")
FORMAT: Final = qn("w:rPr")
LINK: Final = qn("w:hyperlink")

# The signs that stand for things that are no text. No document uses them.
_FIRST_MARK, _LAST_MARK = 0x100000, 0x10FFFD
_MARK: Final = f"{chr(_FIRST_MARK)}-{chr(_LAST_MARK)}"
_MARKS: Final = re.compile(f"[{_MARK}]")
# What a reader does not see: a place where a word may be parted, and a mark.
_UNSEEN: Final = f"[\u00ad\u200b\u2060\ufeff{_MARK}]*"
# Signs that look so much alike that one is written for the other.
_ALIKE: Final = ('"“”„‟«»″', "'‘’‚‛′´`", "-‐‑‒–—−")
_PLAIN: Final = {ord(one): signs[0] for signs in _ALIKE for one in signs}


class CannotChangeError(Exception):
    """A change cannot be made. The text says why."""


class Marks:
    """Stands in for the things in a text that are no text, such as a footnote.

    Each one is a single sign in here. An agent reads words in its place.
    """

    def __init__(self) -> None:
        self._words: dict[str, str] = {}

    def add(self, words: str) -> str:
        """Return the sign for one more thing. ``words`` say what it is."""
        sign = chr(min(_FIRST_MARK + len(self._words), _LAST_MARK))
        self._words[sign] = words
        return sign

    def shown(self, text: str) -> str:
        """Return a text with words in the place of each sign."""
        return _MARKS.sub(lambda found: self._words[found[0]], text)

    def signs(self, words: str) -> str:
        """Return the signs that these words stand for."""
        return "".join(sign for sign, known in self._words.items() if known == words)

    def letters(self, text: str) -> list[str]:
        """Part a text into signs, blanks and the words that stand for a thing."""
        words = sorted(set(self._words.values()), key=len, reverse=True)
        known = "|".join(map(re.escape, words))
        parts = rf"{known}|\s+|." if known else r"\s+|."
        return re.findall(parts, text, re.DOTALL)


@dataclass(frozen=True)
class Letter:
    """A sign, some blanks or a mark, and where it stands in a paragraph."""

    text: str
    begin: int
    end: int
    # The sign of the document, which can be another one that looks like it.
    raw: str


@dataclass(frozen=True)
class Edit:
    """New text for a part of a paragraph."""

    begin: int
    end: int
    new: str


class Passage:
    """Words that are looked for."""

    def __init__(self, words: str, marks: Marks) -> None:
        self._letters = marks.letters(words)
        exact = [f"({_form(one, marks)})" for one in self._letters]
        self._exact = re.compile("".join(exact))
        # Each letter as one that looks like it could stand there.
        self._forms = [f"({_form(one, marks, loose=True)})" for one in self._letters]
        self._loose = re.compile(_UNSEEN.join(self._forms))

    def places(self, raw: str, *, loose: bool) -> list[list[Letter]]:
        """Return each place where the words stand, letter by letter.

        A loose search takes signs for equal that look alike. It passes over what a
        reader does not see.
        """
        pattern = self._loose if loose else self._exact
        return [
            [
                Letter(one, *found.span(at), raw=found[at])
                for at, one in enumerate(self._letters, 1)
            ]
            for found in pattern.finditer(raw)
        ]

    def begins(self, raws: Sequence[str]) -> tuple[int, int, int]:
        """Return how many of the first letters stand in one of these texts.

        Behind it stand the number of that text and the place where the letters end.
        """
        best, many = (0, 0, 0), len(self._forms) + 1
        while best[0] + 1 < many:
            half = (best[0] + many) // 2
            pattern = re.compile(_UNSEEN.join(self._forms[:half]))
            found = ((at, pattern.search(raw)) for at, raw in enumerate(raws))
            at, place = next((one for one in found if one[1]), (0, None))
            if place:
                best = (half, at, place.end())
            else:
                many = half
        return best


def _form(letter: str, marks: Marks, *, loose: bool = False) -> str:
    """Return the pattern of one letter."""
    if signs := marks.signs(letter):
        return f"[{signs}]"
    if loose and letter.isspace():
        return r"\s+"
    alike = next((one for one in _ALIKE if letter in one), "") if loose else ""
    return f"[{re.escape(alike)}]" if alike else re.escape(letter)


def edits_between(
    old: Sequence[Letter], new: str, marks: Marks, *, loose: bool = False
) -> list[Edit]:
    """Return what has to change in a text, word by word.

    With ``loose`` a sign stays that looks like the new one, such as a certain quotation
    mark. Raise ``CannotChangeError`` when the new text loses something that is no text.
    """
    before = _words([one.text for one in old])
    after = [text for text, *_ in _words(marks.letters(new))]
    a, b = (
        [_plain(text) if loose else text for text in texts]
        for texts in ([text for text, *_ in before], after)
    )
    edits: list[Edit] = []
    i = j = 0
    same = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    for i_same, j_same, size in same:
        # Two texts share many blanks and commas. Only a word holds them together.
        if size and not any(_holds(one, marks) for one in a[i_same : i_same + size]):
            for at in range(size):
                # A sign that nobody types stays as well, also between two new words.
                raw = old[before[i_same + at][1]].raw
                if raw != _plain(raw):
                    after[j_same + at] = raw
            continue
        gap = _trimmed(a, b, (i, i_same), (j, j_same))
        if gap is not None:
            edits.append(_edit(old, before, after, gap, marks))
        i, j = i_same + size, j_same + size
    return edits


def _words(letters: Sequence[str]) -> list[tuple[str, int, int]]:
    """Put letters together to words, each with its first letter and the one behind."""
    words: list[tuple[str, int, int]] = []
    for at, letter in enumerate(letters):
        if words and letter.isalnum() and words[-1][0].isalnum():
            text, first, _ = words[-1]
            words[-1] = (text + letter, first, at + 1)
        else:
            words.append((letter, at, at + 1))
    return words


def _plain(text: str) -> str:
    """Return a word as one that looks like it is typed."""
    if text.isspace():
        return "\n" if "\n" in text else " "
    return text.translate(_PLAIN)


def _holds(word: str, marks: Marks) -> bool:
    return word.isalnum() or bool(marks.signs(word))


Gap = tuple[int, int, int, int]


def _trimmed(
    a: Sequence[str], b: Sequence[str], in_a: tuple[int, int], in_b: tuple[int, int]
) -> Gap | None:
    """Leave out what is the same at both ends. Return ``None`` when nothing is left."""
    (i, i_end), (j, j_end) = in_a, in_b
    while i < i_end and j < j_end and a[i] == b[j]:
        i, j = i + 1, j + 1
    while i < i_end and j < j_end and a[i_end - 1] == b[j_end - 1]:
        i_end, j_end = i_end - 1, j_end - 1
    return (i, i_end, j, j_end) if i < i_end or j < j_end else None


def _edit(
    old: Sequence[Letter],
    before: Sequence[tuple[str, int, int]],
    after: Sequence[str],
    gap: Gap,
    marks: Marks,
) -> Edit:
    i, i_end, j, j_end = gap
    for texts, why in (
        (
            [text for text, *_ in before[i:i_end]],
            "The new text leaves out {}, which is no text. It has to stay.",
        ),
        (
            after[j:j_end],
            "{} stands for something that is no text. It cannot be added.",
        ),
    ):
        for text in texts:
            if marks.signs(text):
                raise CannotChangeError(why.format(text))
    if i < i_end:
        begin, end = old[before[i][1]].begin, old[before[i_end - 1][2] - 1].end
    elif i:
        begin = end = old[before[i - 1][2] - 1].end
    else:
        begin = end = old[0].begin if old else 0
    return Edit(begin, end, "".join(after[j:j_end]))


@dataclass
class Piece:
    """A part of a paragraph: the text of one element, or a thing that is no text."""

    text: str
    begin: int
    element: Element
    run: Element
    # Why the text cannot be changed. Empty when it can.
    closed: str

    @property
    def end(self) -> int:
        return self.begin + len(self.text)

    @property
    def is_mark(self) -> bool:
        return bool(_MARKS.match(self.text))

    @property
    def look(self) -> tuple[bytes, Element]:
        """Return what tells the format of this text from that of another one."""
        own = self.run.find(FORMAT)
        link = next(self.run.iterancestors(LINK), None)
        return b"" if own is None else etree.tostring(own, method="c14n"), link


class Text:
    """The text of one paragraph, with the elements that hold its pieces."""

    def __init__(self, paragraph: Element, where: str) -> None:
        self.element = paragraph
        # Its name for a person, such as "block 12" or "block 8 row 2 column 1".
        self.where = where
        self.pieces: list[Piece] = []
        # What somebody deleted while Word recorded the changes.
        self.deleted = ""
        # Word writes a text box twice, for newer and for older programs.
        self.copies: list[Text] = []

    def add(self, text: str, element: Element, run: Element, closed: str) -> None:
        # A sign of a field has no text. New text can stand at its side.
        if text or element.tag == FIELD_SIGN:
            begin = self.pieces[-1].end if self.pieces else 0
            self.pieces.append(Piece(text, begin, element, run, closed))

    @property
    def raw(self) -> str:
        """Return the text as it was read, with a sign for each thing that is none."""
        return "".join(piece.text for piece in self.pieces)

    def letters(self, marks: Marks) -> list[Letter]:
        """Return every sign of the text with its place."""
        parts = re.finditer(r"\s+|.", self.raw, re.DOTALL)
        return [Letter(marks.shown(one[0]), *one.span(), raw=one[0]) for one in parts]

    def refusal(self, edit: Edit) -> str:
        """Return why the text cannot be changed at this place, or an empty text."""
        inside = self._inside(edit)
        if inside:
            return next((piece.closed for piece in inside if piece.closed), "")
        beside = [one for one in self._beside(edit) if not one.is_mark]
        open_ones = [one for one in beside if not one.closed]
        return beside[0].closed if beside and not open_ones else ""

    def with_edits(self, edits: Iterable[Edit]) -> str:
        """Return the text as it is after the changes."""
        text = self.raw
        for edit in _from_the_end(edits):
            # What is no text stays behind the new words.
            kept = "".join(_MARKS.findall(text[edit.begin : edit.end]))
            text = text[: edit.begin] + edit.new + kept + text[edit.end :]
        return text

    def change(self, edits: Sequence[Edit]) -> None:
        """Make the changes in the file. None of them touches another one."""
        for edit in _from_the_end(edits):
            self._make(edit)
        self._tidy()
        for copy in self.copies:
            copy.change(edits)

    def format(self) -> Element | None:
        """Return the format of most of the text, or that of an empty paragraph."""
        weights: Counter[tuple[bytes, Element]] = Counter()
        for piece in self.pieces:
            # The words of a link look like no other ones.
            if not piece.is_mark and piece.look[1] is None:
                weights[piece.look] += len(piece.text)
        if not weights:
            return _of_the_end(self.element)
        look, _ = weights.most_common(1)[0]
        run = next(one.run for one in self.pieces if one.look == look)
        return deepcopy(run.find(FORMAT))

    def _inside(self, edit: Edit) -> list[Piece]:
        return [
            piece
            for piece in self.pieces
            if piece.begin < edit.end and edit.begin < piece.end and not piece.is_mark
        ]

    def _beside(self, edit: Edit) -> list[Piece]:
        return [one for one in self.pieces if one.begin <= edit.begin <= one.end]

    def _make(self, edit: Edit) -> None:
        inside = self._inside(edit)
        holder = self._holder(edit, inside)
        for piece in inside:
            begin = max(edit.begin, piece.begin) - piece.begin
            end = min(edit.end, piece.end) - piece.begin
            put(piece.element, begin, end, edit.new if piece is holder else "")
            _fill_control(piece.element)
        if holder is None:
            put(self._new_text(edit), 0, 0, edit.new)
        elif not inside:
            at = edit.begin - holder.begin
            put(holder.element, at, at, edit.new)
            _fill_control(holder.element)

    def _holder(self, edit: Edit, inside: Sequence[Piece]) -> Piece | None:
        """Return the piece whose format the new text takes.

        That is the format of most of the words that it replaces. Between two formats it
        is the one that most of the paragraph has.
        """
        weights: Counter[tuple[bytes, Element]] = Counter()
        for piece in inside:
            weights[piece.look] += min(edit.end, piece.end) - max(
                edit.begin, piece.begin
            )
        # What is no text stays behind the new words.
        marks = [one.begin for one in self.pieces if one.is_mark]
        stop = min((one for one in marks if one > edit.begin), default=edit.end)
        near = [one for one in inside if one.begin < stop]
        if not inside:
            near = [
                one for one in self._beside(edit) if not (one.is_mark or one.closed)
            ]
            for piece in self.pieces:
                weights[piece.look] += 0 if piece.is_mark else len(piece.text)
        return max(near, key=lambda piece: weights[piece.look], default=None)

    def _new_text(self, edit: Edit) -> Element:
        """Return a new text beside something that is no text, or in an empty line."""
        run, text = OxmlElement("w:r"), OxmlElement("w:t")
        beside = self._beside(edit)
        look = _of_the_end(self.element)
        if beside:
            last = beside[0]
            own = last.run.find(FORMAT)
            look = None if own is None else deepcopy(own)
            # A sign of a footnote stands higher than the text.
            for part in () if look is None else look.findall(qn("w:rStyle")):
                look.remove(part)
        if look is not None:
            run.append(look)
        run.append(text)
        if not beside:
            self.element.append(run)
        elif beside[0].end == edit.begin:
            beside[0].run.addnext(run)
        else:
            beside[0].run.addprevious(run)
        return text

    def _tidy(self) -> None:
        """Take out what the changes left empty."""
        for piece in self.pieces:
            element = piece.element
            if element.tag != TEXT or element.text or element.getparent() is None:
                continue
            element.getparent().remove(element)
            run, around = piece.run, piece.run.getparent()
            if around is not None and all(one.tag == FORMAT for one in run):
                around.remove(run)
                if around.tag == LINK and not len(around):
                    around.getparent().remove(around)


def _from_the_end(edits: Iterable[Edit]) -> list[Edit]:
    """Order changes so that each one leaves the places of the later ones alone."""
    return sorted(edits, key=lambda one: (one.begin, one.end), reverse=True)


def _of_the_end(paragraph: Element) -> Element | None:
    """Return the format of the end of a paragraph. Word writes on with it."""
    found = paragraph.find(f"{qn('w:pPr')}/{FORMAT}")
    if found is None:
        return None
    look = deepcopy(found)
    for name in ("w:ins", "w:del", "w:moveFrom", "w:moveTo", "w:rPrChange"):
        for part in look.findall(qn(name)):
            look.remove(part)
    return look


def put(element: Element, begin: int, end: int, new: str) -> None:
    """Put new text in the place of a part of an element."""
    if element.tag != TEXT:
        # A tab or a break, which is one sign, or the sign of a field.
        if new:
            beside = OxmlElement("w:t")
            if end or element.get(qn("w:fldCharType")) == "end":
                element.addnext(beside)
            else:
                element.addprevious(beside)
            put(beside, 0, 0, new)
        if begin < end:
            element.getparent().remove(element)
        return
    text = element.text or ""
    first, *others = re.split(r"([\n\t])", new)
    rest = text[end:]
    _say(element, text[:begin] + first + ("" if others else rest))
    for sign, words in zip(others[::2], others[1::2], strict=True):
        between = OxmlElement("w:br" if sign == "\n" else "w:tab")
        behind = OxmlElement("w:t")
        element.addnext(between)
        between.addnext(behind)
        _say(behind, words)
        element = behind
    if others:
        _say(element, element.text + rest)


def _say(element: Element, text: str) -> None:
    element.text = text
    if text != text.strip():
        # Word leaves out the blanks at both ends otherwise.
        element.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _fill_control(element: Element) -> None:
    """Take a control for a text for filled. Until then it shows what belongs there."""
    for control in element.iterancestors(qn("w:sdt")):
        shows = control.find(f"{qn('w:sdtPr')}/{qn('w:showingPlcHdr')}")
        if shows is not None:
            shows.getparent().remove(shows)
            for style in list(control.iter(qn("w:rStyle"))):
                style.getparent().remove(style)
