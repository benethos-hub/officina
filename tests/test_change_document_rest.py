"""What no change names stays as it is in a Word document.

What only a removed block needed goes with it.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from io import BytesIO
from types import ModuleType
from typing import Any

import pytest
from docx import Document
from docx.document import Document as WordDocument
from docx.enum.section import WD_ORIENT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm

from word_pieces import (
    Word,
    add,
    control,
    field,
    full,
    link,
    note,
    picture,
    report,
    run,
    sections,
    xml,
)


def test_what_no_change_names_stays_byte_for_byte(word: Word) -> None:
    done = word.change(
        full(),
        {"block": "Nobody parks", "text": "Few park."},
        {"after": 3, "add": "A new line."},
    )
    assert done.code == 0, done.err
    assert "15 blocks are the same as before." in done.out
    before, after = word.file("old.docx"), word.file()
    assert before.keys() == after.keys()
    changed = {name for name in before if before[name] != after[name]}
    # The second one says when the file was saved, and by whom.
    assert changed == {"word/document.xml", "docProps/core.xml"}
    old, new = (
        [parse_xml(one["word/document.xml"])[0][at].xml for at in range(count)]
        for one, count in ((before, 17), (after, 18))
    )
    assert [one for one in new if one not in old] == [new[3], new[9]]
    assert [one for one in old if one not in new] == [old[8]]
    about = word.made().core_properties
    assert about.last_modified_by == ""
    assert about.modified is not None and about.modified.year > 2013


def test_a_document_with_missing_parts_gets_none_added(word: Word) -> None:
    document = report()
    for kind in ("settings", "core-properties", "numbering", "theme"):
        for one in (document.part.rels, document.part.package.rels):
            for name in [n for n, rel in one.items() if rel.reltype.endswith(kind)]:
                del one[name]
    done = word.change(document, {"replace": "Nobody parks", "with": "x"})
    assert done.code == 0, done.err
    names = word.file().keys()
    assert names == word.file("old.docx").keys()
    assert not any("settings" in one or "docProps/core" in one for one in names)


def test_what_a_removed_block_pointed_to_goes_too(word: Word) -> None:
    document = full()
    add(
        document,
        run("A second"),
        note("footnote", 3),
        link(document, "https://b.example", run("b")),
    )
    document.add_picture(BytesIO(picture(colour=90)), width=Cm(3))
    root = document.part.package
    part = next(
        one for one in root.iter_parts() if one.partname == "/word/footnotes.xml"
    )
    more = f'<w:footnote w:id="3"><w:p>{run("Secret")}</w:p></w:footnote>'
    part._blob = part.blob.replace(b"</w:footnotes>", f"{more}</w:footnotes>".encode())
    document.save(str(word.folder / "new.docx"))
    assert [one for one in word.blocks() if one.startswith("footnote")] == [
        "footnote 1: The rules of 2025.",
        "footnote 2: Secret",
    ]
    done = word.change(None, {"remove": [17, 18]})
    assert done.code == 0, done.err
    files = word.file()
    assert b"Secret" not in b"".join(files.values())
    assert b"b.example" not in b"".join(files.values())
    assert b"The rules of 2025." in files["word/footnotes.xml"]
    assert len([one for one in files if "/media/" in one]) == 1
    # A remark goes with its text, and the picture that another block shows stays.
    done = word.change(None, {"remove": 15})
    assert done.code == 0, done.err
    assert b"Is that so?" not in b"".join(word.file().values())
    assert len([one for one in word.file() if "/media/" in one]) == 1


def test_bookmarks_lose_no_half(word: Word) -> None:
    document = Document()
    add(document, '<w:bookmarkStart w:id="1" w:name="a"/>', run("One"))
    add(document, run("Two"), '<w:bookmarkEnd w:id="1"/>')
    add(document, '<w:bookmarkStart w:id="2" w:name="b"/>', run("Three"))
    document.paragraphs[-1]._p.append(xml('<w:bookmarkEnd w:id="2"/>'))
    add(document, run("See "), *field(" REF b \\h ", run("Three")))
    add(document, f'<w:hyperlink w:anchor="b">{run("there")}</w:hyperlink>')
    done = word.change(document, {"remove": [2, 3]})
    assert done.code == 0, done.err
    assert '1. removed blocks 2 to 3, from text "Two" to text "Three"' in done.out
    assert "Blocks 4, 5 refer to a place that was removed." in done.out
    assert b"bookmark" not in word.file()["word/document.xml"]
    done = word.change(document, {"remove": [3, 4]})
    assert "Block 5 refers to a place that was removed." in done.out
    done = word.change(document, {"remove": 2})
    assert "to a place" not in done.out
    text = word.file()["word/document.xml"]
    assert text.count(b"bookmark") == 2 and b'w:name="b"' in text


def test_a_text_that_word_makes_goes_as_a_whole(word: Word) -> None:
    document = Document()
    document.add_paragraph("In front")
    begin, instruction, middle, *_, end = field(' TOC \\o "1-3" ')
    add(document, begin, instruction, middle, run("Chapter 1"))
    add(document, run("Chapter 2"))
    add(document, end)
    document.add_heading("Chapter 1", 1)
    document.add_paragraph("Behind")
    done = word.change(document, {"replace": "Behind", "with": "After"})
    assert done.code == 0, done.err
    assert "The document has a table of contents." in done.out
    assert word.blocks()[:4] == [
        "1 text: In front",
        "2-4 text that Word makes by itself (TOC)",
        "5 heading 1: Chapter 1",
        "6 text: After",
    ]
    for change, why in (
        ({"remove": 3}, "The blocks 2 to 4 are one text that Word makes by itself."),
        ({"after": 3, "add": "x"}, "Block 3 lies inside of a text that Word makes"),
        ({"block": 3, "text": "x"}, "in a field that Word fills by itself"),
        ({"block": "Chapter 2", "text": "x"}, "in a field that Word fills by itself"),
    ):
        assert why in word.change(document, change).err
    # The heading counts, and not the line that repeats it.
    done = word.change(document, {"block": "Chapter 1", "text": "Costs"})
    assert "block 5" in done.out
    for around in (
        {"after": 4, "add": "x"},
        {"after": 1, "add": "x"},
        {"remove": [2, 4]},
    ):
        done = word.change(document, around)
        assert done.code == 0, done.err
    assert "table of contents" not in done.out


def test_references_inside_of_a_table_of_contents_are_no_remark(word: Word) -> None:
    document = Document()
    of_page = field(" PAGEREF _a ", run("3"))
    begin, instruction, middle, end = field(" TOC ")
    add(document, begin, instruction, middle, run("Costs "), *of_page)
    # An address around the page is a field too.
    add(document, *field(" HYPERLINK b ", run("Risks "), *of_page), end)
    document.add_paragraph("Behind")
    done = word.change(document, {"replace": "Behind", "with": "After"})
    assert "The document has a table of contents. The program" in done.out
    # What a condition shows is one, and so is a reference outside.
    inner = field(" REF a ", run("4"))
    for parts in (of_page, field(" IF 1 = 1 ", *inner), [_simple(" NOTEREF a ")]):
        add(document, *parts)
        done = word.change(document, {"replace": "Behind", "with": "After"})
        assert "a table of contents, cross references. The program" in done.out
        document.paragraphs[-1]._p.getparent().remove(document.paragraphs[-1]._p)


def _simple(instruction: str) -> str:
    return f'<w:fldSimple w:instr="{instruction}">{run("5")}</w:fldSimple>'


def test_a_control_around_blocks_stays_whole(word: Word) -> None:
    document = Document()
    document.add_paragraph("Above")
    inside = control(*(f"<w:p>{run(text)}</w:p>" for text in ("One", "Two")))
    document.paragraphs[0]._p.addnext(xml(control(inside)))
    document.add_paragraph("Below")
    done = word.change(
        document,
        {"after": 2, "add": "Within"},
        {"after": 3, "add": "Behind"},
        {"after": 1, "add": "In front"},
    )
    assert done.code == 0, done.err
    around = [one.partition(": ")[2] for one in word.blocks()]
    assert around == ["Above", "In front", "One", "Within", "Two", "Behind", "Below"]
    body = word.made().element.body
    held = [one.text for one in body.iterfind(f"{qn('w:sdt')}//{qn('w:t')}")]
    assert held == ["One", "Within", "Two"]
    # An empty control goes with its blocks.
    done = word.change(None, {"remove": [3, 5]})
    assert done.code == 0, done.err
    assert b"<w:sdt" not in word.file()["word/document.xml"]


def test_a_chapter_ends_in_front_of_its_page_break(word: Word) -> None:
    document = Document()
    for name in ("Costs", "Risks"):
        document.add_heading(name, 1)
        document.add_paragraph(f"About {name}")
        document.add_paragraph()
        add(document, '<w:r><w:br w:type="page"/></w:r>')
    done = word.change(
        document,
        {"after": "Costs", "chapter": True, "add": "More."},
        {"after": 8, "add": "Behind all."},
    )
    assert done.code == 0, done.err
    assert [one.partition(" ")[2] for one in word.blocks()] == [
        "heading 1: Costs",
        "text: About Costs",
        "text: More.",
        "empty",
        "text: [page break]",
        "heading 1: Risks",
        "text: About Risks",
        "empty",
        "text: [page break]",
        "text: Behind all.",
    ]
    done = word.change(document, {"remove": "Costs", "chapter": True})
    assert word.blocks()[0] == "1 heading 1: Risks"


def shape(document: WordDocument) -> list[tuple[str, bool, list[str]]]:
    """Return the header of each section, whether it lies across, and its text."""
    found: list[tuple[str, bool, list[str]]] = []
    texts: list[str] = []
    ends = [one._sectPr for one in document.sections]
    for block in document.element.body:
        texts += ["".join(one.text or "" for one in block.iter(qn("w:t")))]
        for at, end in enumerate(ends):
            if end is block or any(end is one for one in block.iterdescendants()):
                section = document.sections[at]
                across = section.orientation == WD_ORIENT.LANDSCAPE
                head = section.header.paragraphs[0].text
                found.append((head, across, [one for one in texts if one]))
                texts = []
    return found


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            [{"remove": 2}],
            [
                ("Head 1", False, ["One"]),
                ("Head 2", True, ["Two", "End of two"]),
                ("Head 2", False, ["Three"]),
            ],
        ),
        (
            [{"after": 2, "add": "New"}],
            [
                ("Head 1", False, ["One", "End of one", "New"]),
                ("Head 2", True, ["Two", "End of two"]),
                ("Head 2", False, ["Three"]),
            ],
        ),
        (
            [{"remove": [3, 4]}],
            [("Head 1", False, ["One", "End of one"]), ("Head 2", False, ["Three"])],
        ),
        (
            [{"remove": 5}],
            [
                ("Head 1", False, ["One", "End of one"]),
                ("Head 2", True, ["Two", "End of two"]),
            ],
        ),
        (
            [{"remove": [1, 4]}],
            [("Head 2", False, ["Three"])],
        ),
        (
            [{"remove": [2, 5]}, {"after": 1, "add": "New"}],
            [("Head 1", False, ["One", "New"])],
        ),
    ],
)
def test_each_section_keeps_its_page_and_its_header(
    changes: list[object], expected: list[tuple[str, bool, list[str]]], word: Word
) -> None:
    done = word.change(sections(), *changes)
    assert done.code == 0, done.err
    assert shape(word.made()) == expected


def test_a_section_can_end_with_a_table(word: Word) -> None:
    document = sections()
    done = word.change(document, {"after": 2, "add": "| a | b |\n|---|---|\n| 1 | 2 |"})
    assert done.code == 0, done.err
    # Its end needs a paragraph behind the table.
    assert [(one[1], one[2]) for one in shape(word.made())][0] == (
        False,
        ["One", "End of one", "ab12"],
    )
    assert "4 empty (a section of pages ends here)" in word.blocks()
    done = word.change(None, {"remove": 4})
    assert done.code == 0, done.err
    assert "4 empty (a section of pages ends here)" in word.blocks()


def test_a_section_can_end_with_a_paragraph_of_its_own(word: Word) -> None:
    document = sections(is_apart=True)
    done = word.change(document, {"remove": [3, 4]}, {"after": 6, "add": "New"})
    assert done.code == 0, done.err
    assert shape(word.made()) == [
        ("Head 1", False, ["One", "End of one"]),
        ("Head 2", True, ["End of two"]),
        ("Head 2", False, ["New", "Three"]),
    ]
    assert "5 blocks are the same as before." in done.out


def test_the_document_tells_what_a_person_has_to_know(word: Word) -> None:
    document = report()
    settings = document.settings.element
    settings.append(xml("<w:trackRevisions/>"))
    settings.append(xml('<w:documentProtection w:enforcement="1" w:edit="forms"/>'))
    kinds = "http://schemas.openxmlformats.org/package/2006/relationships"
    seal = Part(PackURI("/_xmlsignatures/a.sigs"), "a/b", b"", document.part.package)
    document.part.package.relate_to(seal, f"{kinds}/digital-signature/origin")
    done = word.change(document, {"remove": 9})
    for words in (
        "Word records who changes what in this document.",
        "A person protected this document against changes in Word.",
        "The document carries a digital signature. It does not hold any more",
    ):
        assert words in done.out
        assert words in word.run("old.docx").out
    settings.remove(settings[-1])
    settings[-1].set(qn("w:val"), "0")
    assert "Word records" not in word.change(document, {"remove": 9}).out


def test_a_mistake_of_the_program_writes_nothing(
    word: Word, program: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    texts = importlib.import_module("word.texts")
    right: Callable[..., None] = texts.put

    def forgets_a_word(element: Any, begin: int, end: int, new: str) -> None:
        right(element, begin, end, new[:-1])

    monkeypatch.setattr(texts, "put", forgets_a_word)
    done = word.change(report(), {"replace": "Nobody", "with": "Everybody"})
    assert (done.code, done.out) == (1, "")
    assert 'its check found it: "Everybody parks."' in done.err
    assert not (word.folder / "new.docx").exists()
    monkeypatch.undo()
    order = importlib.import_module("word.block_order")

    def takes_too_much(element: Any, top: Any) -> None:
        element.getparent().remove(element.getnext())

    def changes_another_one(element: Any, top: Any) -> None:
        element.getparent().remove(element)
        next(top.iter(qn("w:t"))).text = "Other fees"

    for wrong, what in ((takes_too_much, "order"), (changes_another_one, "block 1")):
        monkeypatch.setattr(order, "take_out", wrong)
        done = word.change(report(), {"remove": 9})
        assert done.code == 1
        assert f"a mistake, and its check found it: {what}." in done.err
