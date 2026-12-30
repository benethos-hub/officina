"""What the program adds to a Word document looks like the text around it."""

from __future__ import annotations

from typing import Any

import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Twips

from word_pieces import (
    Word,
    by_text,
    full,
    item,
    looks,
    many_levels,
    picture,
    places,
    report,
    xml,
)


def test_new_text_looks_like_the_text_around_it(word: Word) -> None:
    document = report()
    for one in document.paragraphs[2:4]:
        one.paragraph_format.page_break_before = True
        one.runs[0].font.highlight_color = WD_COLOR_INDEX.YELLOW
    heading = document.paragraphs[4].runs[0]
    heading.font.name, heading.font.color.rgb = "Georgia", RGBColor(200, 0, 0)
    done = word.change(
        document,
        {
            "after": 4,
            "add": "New **bold** and `code`.\n\n# A chapter\n\n### Deep\n\n> Said so.",
        },
        {"after": "Yours", "add": "With a name", "like": 13},
        {"after": "Yours", "add": "Large", "like": 1},
    )
    assert done.code == 0, done.err
    assert (
        '1. added behind block 4: paragraph, heading 1 "A chapter", heading 3 "Deep",'
        " paragraph"
    ) in done.out
    made = by_text(word.made())
    new = made["New bold and code."]
    assert looks(new) == [
        ("New ", False, False),
        ("bold", True, False),
        (" and ", False, False),
        ("code", False, False),
        (".", False, False),
    ]
    assert [one.font.name for one in new.runs] == ["Arial"] * 3 + [None, "Arial"]
    assert {one.font.size for one in new.runs} == {Pt(10)}
    assert new.runs[3].style.name == "Code Text"
    assert new.paragraph_format.space_after == Pt(6)
    # What belongs to one place alone stays there.
    assert new.paragraph_format.page_break_before is None
    assert new.runs[0].font.highlight_color is None
    chapter = made["A chapter"]
    assert chapter.style.name == "Heading 1"
    assert chapter.runs[0].font.name == "Georgia"
    assert made["Deep"].style.name == "Heading 3"
    assert made["Said so."].style.name == "Quote"
    assert made["Said so."].runs[0].font.name == "Arial"
    # The text at the end of the document has no look that was set by hand.
    assert made["With a name"].runs[0].font.name is None
    assert made["Large"].style.name == "Title"


def test_new_text_takes_after_the_nearest_of_its_kind(word: Word) -> None:
    document = Document()
    for number in range(20):
        document.add_paragraph(f"Text {number}")
        name = "Arial" if number < 13 else "Georgia"
        document.paragraphs[-1].runs[0].font.name = name
    document.add_paragraph("Said", style="Quote").runs[0].font.name = "Courier New"
    done = word.change(document, {"after": 20, "add": "New\n\n> Said too"})
    assert done.code == 0, done.err
    made = by_text(word.made())
    assert made["New"].runs[0].font.name == "Georgia"
    assert made["Said too"].style.name == "Quote"
    assert made["Said too"].runs[0].font.name == "Courier New"


def test_each_chapter_can_begin_on_a_new_page(word: Word) -> None:
    document = report()
    for one in document.paragraphs:
        if one.style is not None and one.style.name == "Heading 1":
            one.paragraph_format.page_break_before = True
    done = word.change(document, {"after": "Yours", "add": "# More\n\n## Below\n\n---"})
    assert done.code == 0, done.err
    made = by_text(word.made())
    assert made["More"].paragraph_format.page_break_before is True
    assert made["Below"].paragraph_format.page_break_before is None
    assert b'<w:br w:type="page"/>' in word.file()["word/document.xml"]


def test_texts_kept_apart_by_empty_paragraphs_stay_so(word: Word) -> None:
    document = Document()
    for text in ("One", "Two", "Three"):
        document.add_paragraph(text)
        document.add_paragraph().paragraph_format.space_after = Pt(3)
    for text in ("a", "b"):
        document.add_paragraph(text, style="List Bullet")
    document.add_heading("Heading", 1)
    document.add_paragraph("Below")
    done = word.change(
        document,
        {"after": 1, "add": "New 1\n\nNew 2"},
        {"after": 4, "add": "New 3"},
        {"after": "Below", "add": "New 4\n\n## Deep\n\nNew 5\n\n- x\n- y"},
    )
    assert done.code == 0, done.err
    assert [one.partition(" ")[2].partition(": ")[2] for one in word.blocks()] == [
        *("One", "", "New 1", "", "New 2", "", "Two", "", "New 3", "", "Three", ""),
        *("a", "b", "Heading", "Below", "", "New 4", "", "Deep", "New 5", "", "x", "y"),
    ]
    empty = [one for one in word.made().paragraphs if not one.text]
    assert {one.paragraph_format.space_after for one in empty} == {Pt(3)}


def test_a_table_alone_can_be_kept_apart(word: Word) -> None:
    document = Document()
    document.add_paragraph("One")
    document.add_paragraph("Two")
    document.add_paragraph()
    document.add_table(rows=2, cols=1)
    document.add_paragraph()
    document.add_paragraph("Three")
    table = "| a |\n|---|\n| 1 |"
    done = word.change(
        document,
        {"after": "Two", "add": table},
        {"after": "Three", "add": f"Four\n\n{table}\n\nFive"},
    )
    assert done.code == 0, done.err
    listed = [one.partition(" ")[2] for one in word.blocks() if one[0] != " "]
    apart = ("empty", "table, 2 rows, 1 columns:", "empty")
    assert listed == [
        *("text: One", "text: Two", *apart, *apart[1:]),
        *("text: Three", "text: Four", *apart, "text: Five"),
    ]


def test_a_document_without_our_styles_gets_what_it_lacks(word: Word) -> None:
    document = report()
    kept = ("Normal", "Title", "Heading 1", "Heading 2", "Light Grid Accent 1")
    for style in list(document.styles):
        if style.name not in (*kept, "Default Paragraph Font", "Normal Table"):
            style.element.getparent().remove(style.element)
    for name in ("numbering", "stylesWithEffects"):
        rels = document.part.rels
        for one in [key for key, rel in rels.items() if rel.reltype.endswith(name)]:
            del rels[one]
    (word.folder / "a.png").write_bytes(picture())
    text = (
        "### Third\n\n- point\n  1. deep\n\n> Said\n\n```\nx = 1\n```\n\n"
        "![A picture](a.png)\n\nSee [this](https://new.example) and `y`."
    )
    done = word.change(document, {"after": 4, "add": text})
    assert done.code == 0, done.err
    assert [one for one in done.out.splitlines() if "had no style" in one] == [
        "The document had no style for a heading of level 3. One was made from that of"
        " level 2.",
        "The document had no style Quote. One was added.",
        "The document had no style Code Block. One was added.",
        "The document had no style Caption. One was added.",
        "The document had no style Code Text. One was added.",
    ]
    made = word.made()
    third = made.styles["Heading 3"]
    assert third.element.pPr.find(qn("w:outlineLvl")).get(qn("w:val")) == "2"
    # The style for single letters that belongs to level 2 is not that of level 3.
    assert third.element.find(qn("w:link")) is None
    assert third.font.size < made.styles["Heading 2"].font.size
    listed = word.blocks()
    assert "5 heading 3: Third" in listed
    assert "6 list: point" in listed
    assert "7 numbered list, level 2: deep" in listed
    assert "10 text: [Picture]" in listed
    assert "11 caption: A picture" in listed
    paragraph = by_text(made)["See this and y."]
    assert [one.address for one in paragraph.hyperlinks] == ["https://new.example"]
    for style in ("Quote", "Caption"):
        assert made.styles[style].font.name is None


def test_a_new_picture_and_a_link_come_with_their_files(word: Word) -> None:
    document = full()
    document.styles.add_style("Hyperlink", WD_STYLE_TYPE.CHARACTER)
    (word.folder / "in").mkdir()
    (word.folder / "in" / "new.png").write_bytes(picture(400, 200, 7))
    done = word.change(
        document,
        {"after": 9, "add": "![Our car](in/new.png)\n\nSee [it](https://car.example)."},
    )
    assert done.code == 0, done.err
    files = word.file()
    pictures = {files[one] for one in files if "/media/" in one}
    assert pictures == {picture(400, 200, 7), picture()}
    made = word.made()
    assert "11 caption: Our car" in word.blocks()
    numbers = [one.get("id") for one in made.element.iter(qn("wp:docPr"))]
    assert len(numbers) == len(set(numbers)) == 2
    link = by_text(made)["See it."].hyperlinks[0]
    assert link.address == "https://car.example"
    # The style of the document says how a link looks.
    letters = link.runs[0]
    assert letters.style.name == "Hyperlink"
    assert letters.font.underline is None and letters.font.color.rgb is None


def test_a_document_without_a_block_can_be_filled(word: Word) -> None:
    done = word.change(Document(), {"after": 0, "add": "# Title\n\n- one\n\nText"})
    assert done.code == 0, done.err
    assert word.blocks() == ["1 heading 1: Title", "2 list: one", "3 text: Text"]
    assert "0 blocks are the same as before." in done.out
    done = word.change(None, {"after": 1, "add": "| a |\n|---|\n| 1 |"})
    assert done.code == 0, done.err


def test_a_document_can_be_the_model_for_a_new_one(word: Word) -> None:
    document = report()
    document.sections[0].page_width = Cm(18)
    text = "Dear reader,\n\nit **is** new.\n\n# Costs\n\nNone."
    done = word.change(document, {"remove": [1, 13]}, {"after": 13, "add": text})
    assert done.code == 0, done.err
    assert "0 blocks are the same as before." in done.out
    assert word.blocks() == [
        "1 text: Dear reader,",
        "2 text: it is new.",
        "3 heading 1: Costs",
        "4 text: None.",
        "header 1: Example Ltd, parking",
    ]
    made = word.made()
    assert made.sections[0].page_width == document.sections[0].page_width
    assert "Light Grid Accent 1" in made.styles


def test_items_join_the_list_that_they_stand_beside(word: Word) -> None:
    document = Document()
    for text, style in (
        *(("one", "List Number"), ("two", "List Number"), ("text", None)),
        *(("a", "List Bullet"), ("a1", "List Bullet 2"), ("b", "List Bullet")),
    ):
        document.add_paragraph(text, style=style)
    done = word.change(
        document,
        {"after": 2, "add": "7. three\n8. four"},
        {"after": 0, "add": "1. zero"},
        {"after": 3, "add": "1. new\n   - below\n2. next\n\nBetween."},
        {"after": 6, "add": "  - b1\n\n    goes on\n- c"},
        {"after": 4, "add": "- a0", "like": 5},
    )
    assert done.code == 0, done.err
    assert word.blocks() == [
        "1 numbered list: zero",
        "2 numbered list: one",
        "3 numbered list: two",
        "4 numbered list: three",
        "5 numbered list: four",
        "6 text: text",
        "7 numbered list: new",
        "8 list, level 2: below",
        "9 numbered list: next",
        "10 text: Between.",
        "11 list: a",
        "12 list: a0",
        "13 list: a1",
        "14 list: b",
        "15 list, level 2: b1",
        "16 text: goes on",
        "17 list: c",
    ]
    # Their style says already which list they are in.
    assert {"three", "a0", "c"}.isdisjoint(places(word.made()))


def test_an_item_goes_on_at_the_level_in_front_of_it(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "lowerLetter", "bullet")
    for level, text in ((0, "A"), (1, "a"), (1, "b"), (0, "B")):
        item(document, number, level, text)
    document.add_paragraph("Text")
    done = word.change(
        document,
        {"after": "B", "add": "  1. under B\n     - deep\n2. C\n- a dot\n1. another"},
        {"after": "b", "add": "1. c\n   - deeper"},
        {"after": "b", "add": "1. between", "like": 1},
        {"after": "Text", "add": "1. anew\n2. more\n\nBetween.\n\n4. four"},
    )
    assert done.code == 0, done.err
    listed = [one.partition(" ")[2] for one in word.blocks()]
    assert listed == [
        "numbered list: A",
        "numbered list, level 2: a",
        "numbered list, level 2: b",
        "numbered list, level 2: c",
        "list, level 3: deeper",
        "numbered list: between",
        "numbered list: B",
        "numbered list, level 2: under B",
        "list, level 3: deep",
        "numbered list: C",
        "list: a dot",
        "numbered list: another",
        "text: Text",
        "numbered list: anew",
        "numbered list: more",
        "text: Between.",
        "numbered list: four",
    ]
    own, found = int(number), places(word.made())
    joined = ("a", "c", "between", "B", "under B", "C", "deeper", "deep")
    assert {found[one][0] for one in joined} == {own}
    others = [found[one][0] for one in ("a dot", "another", "anew", "four")]
    assert len({own, *others}) == 5
    assert found["anew"] == found["more"]
    # They count as the list does that they look like, from a number of their own.
    rules = word.made().part.numbering_part.element
    for list_of, begins in ((others[1], "1"), (others[2], "1"), (others[3], "4")):
        one = next(n for n in rules.iterchildren(qn("w:num")) if n.numId == list_of)
        assert one.find(qn("w:abstractNumId")).get(qn("w:val")) == "77"
        start = one.find(f"{qn('w:lvlOverride')}/{qn('w:startOverride')}")
        assert start.get(qn("w:val")) == begins


def test_an_item_can_go_below_one_without_any_there(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "lowerLetter")
    item(document, number, 0, "A")
    done = word.change(document, {"after": 1, "add": "  1. first\n  2. more\n2. B"})
    assert done.code == 0, done.err
    made = word.made()
    assert places(made) == {
        text: (int(number), level)
        for text, level in (("A", 0), ("first", 1), ("more", 1), ("B", 0))
    }
    # The rule of the list says how far each level stands in.
    assert {one.paragraph_format.left_indent for one in made.paragraphs} == {None}


def test_an_item_looks_like_the_others_on_a_level_that_the_list_lacks(
    word: Word,
) -> None:
    document = Document()
    document.add_paragraph("Text")
    for style in ("List Bullet", "List Number"):
        # A list of Word that belongs to a style has one level alone.
        document.add_paragraph(style, style=style)
    done = word.change(
        document,
        {"after": 2, "add": "  - a\n  - b\n    1. c\n    2. d"},
        {"after": 3, "add": "   1. e\n   2. f\n      - g"},
    )
    assert done.code == 0, done.err
    assert [one.partition(" ")[2] for one in word.blocks()] == [
        "text: Text",
        "list: List Bullet",
        "list, level 2: a",
        "list, level 2: b",
        "numbered list, level 3: c",
        "numbered list, level 3: d",
        "numbered list: List Number",
        "numbered list, level 2: e",
        "numbered list, level 2: f",
        "list, level 3: g",
    ]
    made = by_text(word.made())
    assert {made[one].style.name for one in "abg"} == {"List Bullet"}
    assert {made[one].style.name for one in "cdef"} == {"List Number"}


@pytest.mark.parametrize(
    ("of_text", "of_items"),
    [(None, "List Paragraph"), ("Normal", "List Paragraph"), ("Body Text", None)],
)
def test_the_first_item_of_its_kind_gets_the_style_for_items(
    of_text: str | None, of_items: str | None, word: Word
) -> None:
    document = Document()
    document.add_paragraph("Text", style="Body Text" if of_text else None)
    if of_text == "Normal":
        # Another program than Word names the plain style as well.
        look: Any = document.paragraphs[0]._p.pPr
        look.pStyle.val = "Normal"
    document.add_paragraph("a", style="List Bullet")
    change = {"after": 2, "add": "- b\n\n1. one\n2. two"}
    done = word.change(document, change)
    assert done.code == 0, done.err
    made = by_text(word.made())
    assert made["b"].style.name == "List Bullet"
    for one in ("one", "two"):
        assert made[one].style.name == (of_items or of_text)
        assert made[one].paragraph_format.left_indent is None
    # Without such a style they look like the text.
    style: Any = document.styles["List Paragraph"].element
    style.getparent().remove(style)
    done = word.change(document, change)
    assert done.code == 0, done.err
    assert by_text(word.made())["one"].style.name == (of_text or "Normal")


def test_an_item_can_leave_the_level_in_front_of_it(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "lowerLetter")
    for level, text in ((0, "A"), (1, "a"), (1, "b")):
        item(document, number, level, text)
        document.paragraphs[-1].paragraph_format.left_indent = Twips(900 + level)
    document.add_paragraph("Text")
    done = word.change(
        document, {"after": "b", "add": "1. B\n   1. c\n   2. d\n2. C", "like": "A"}
    )
    assert done.code == 0, done.err
    made = word.made()
    own = int(number)
    assert places(made) == {
        text: (own, level)
        for text, level in (
            *(("A", 0), ("a", 1), ("b", 1)),
            *(("B", 0), ("c", 1), ("d", 1), ("C", 0)),
        )
    }
    # An item stands in as far as the others of its level.
    indents = {one.text: one.paragraph_format.left_indent for one in made.paragraphs}
    assert indents["B"] == indents["C"] == indents["A"] == Twips(900)
    assert indents["c"] == indents["d"] == indents["a"] == Twips(901)


def test_an_item_below_another_one_can_begin_with_any_number(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "decimal")
    item(document, number, 0, "A")
    document.paragraphs[0].paragraph_format.left_indent = Twips(900)
    text = "1. B\n   3. three\n   4. four\n\n      goes on"
    done = word.change(document, {"after": 1, "add": text})
    assert done.code == 0, done.err
    found = places(word.made())
    assert found["B"] == (int(number), 0)
    assert found["three"] == found["four"] != (int(number), 1)
    rules = word.made().part.numbering_part.element
    own = next(
        one for one in rules.iterchildren(qn("w:num")) if one.numId == found["three"][0]
    )
    begin = own.find(qn("w:lvlOverride"))
    assert begin.get(qn("w:ilvl")) == "1"
    assert begin.find(qn("w:startOverride")).get(qn("w:val")) == "3"
    # What a person set for one level is not meant for another one.
    made = by_text(word.made())
    assert made["three"].paragraph_format.left_indent is None
    assert made["goes on"].paragraph_format.left_indent == Twips(1000)


def test_new_items_go_into_the_list_behind_them(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "bullet")
    document.add_paragraph("Text")
    for level, text in ((0, "A"), (1, "a"), (0, "B")):
        item(document, number, level, text)
    document.add_paragraph("Behind")
    for change, joins in (
        ({"after": 1, "add": "First:\n\n1. zero\n   - below\n\n   goes on"}, True),
        ({"after": 1, "add": "1. zero\n\nBetween."}, False),
        ({"after": 1, "add": "1. zero\n\n---"}, False),
    ):
        done = word.change(document, change)
        assert done.code == 0, done.err
        found = places(word.made())
        assert found["A"] == (int(number), 0)
        assert (found["zero"] == found["A"]) is joins
        if "below" in found:
            assert found["below"] == (int(number), 1)
    # What goes on with an item stands below its text.
    done = word.change(document, {"after": 4, "add": "  goes on\n\n- a dot"})
    made = by_text(word.made())
    assert made["goes on"].paragraph_format.left_indent == Twips(500)
    assert places(word.made())["a dot"][0] != int(number)


def test_text_can_look_like_an_item(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "bullet")
    item(document, number, 0, "A")
    item(document, number, 1, "a")
    document.add_paragraph("Text")
    document.paragraphs[0].runs[0].italic = True
    done = word.change(
        document,
        {"after": 3, "add": "B", "like": 1},
        {"after": 3, "add": "- c", "like": 2},
        {"after": 2, "add": "- b", "like": 1},
    )
    assert done.code == 0, done.err
    assert [one.partition(" ")[2] for one in word.blocks()] == [
        "numbered list: A",
        "list, level 2: a",
        "list: b",
        "text: Text",
        "numbered list: B",
        "list, level 2: c",
    ]
    made = by_text(word.made())
    assert [made[one].runs[0].italic for one in ("B", "c")] == [True, None]


def test_a_list_can_take_its_rules_from_elsewhere(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal", "decimal")
    rules = document.part.numbering_part.element
    # One list has a level of its own, and one is told by a style.
    own = next(
        one for one in rules.iterchildren(qn("w:num")) if one.numId == int(number)
    )
    level = '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/></w:lvl>'
    own.append(xml(f'<w:lvlOverride w:ilvl="0">{level}</w:lvlOverride>'))
    kinds = (
        '<w:abstractNum w:abstractNumId="88"><w:numStyleLink w:val="S"/>',
        '<w:abstractNum w:abstractNumId="89"><w:styleLink w:val="S"/>'
        '<w:lvl w:ilvl="0"><w:numFmt w:val="upperRoman"/></w:lvl>',
    )
    for kind in kinds:
        rules.insert(0, xml(f"{kind}</w:abstractNum>"))
    linked = str(rules.add_num(88).numId)
    item(document, number, 0, "a dot")
    item(document, number, 1, "a number")
    document.add_paragraph("Text")
    item(document, linked, 0, "Roman")
    item(document, "4711", 0, "nowhere")
    item(document, "0", 0, "taken out")
    done = word.change(document, {"after": 4, "add": "1. joined"})
    assert done.code == 0, done.err
    assert [one.partition(" ")[2] for one in word.blocks()] == [
        *("list: a dot", "numbered list, level 2: a number", "text: Text"),
        *("numbered list: Roman", "numbered list: joined"),
        *("list: nowhere", "text: taken out"),
    ]


def test_a_list_of_a_style_stands_where_the_style_says(word: Word) -> None:
    document = Document()
    style: Any = document.styles["List Number"]
    style.paragraph_format.left_indent = Twips(1500)
    document.add_paragraph("one", style="List Number")
    document.add_paragraph("Text")
    done = word.change(document, {"after": 2, "add": "1. anew\n\n   goes on"})
    assert done.code == 0, done.err
    made = by_text(word.made())
    # The rule of a list that a paragraph names itself goes before its style.
    assert made["anew"].style.name == "List Number"
    assert made["anew"].paragraph_format.left_indent == Twips(1500)
    assert made["goes on"].paragraph_format.left_indent == Twips(1500)


def test_an_item_can_name_another_list_than_its_style(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal")
    style: Any = document.styles["List Number"]
    style.paragraph_format.left_indent = Twips(1500)
    item(document, number, 0, "own")
    document.paragraphs[0].style = style
    done = word.change(document, {"after": 1, "add": "1. more\n\n   goes on"})
    assert done.code == 0, done.err
    made = by_text(word.made())
    assert made["more"].paragraph_format.left_indent is None
    assert made["goes on"].paragraph_format.left_indent == Twips(500)


def test_new_items_take_after_those_of_their_level(word: Word) -> None:
    document = Document()
    number = many_levels(document, "bullet", "bullet")
    item(document, number, 0, "A")
    item(document, number, 1, "a")
    document.paragraphs[0].runs[0].italic = document.paragraphs[1].runs[0].bold = True
    document.add_paragraph("Text")
    done = word.change(document, {"after": "Text", "add": "- B\n  - b"})
    assert done.code == 0, done.err
    assert [looks(one) for one in word.made().paragraphs[-2:]] == [
        [("B", False, True)],
        [("b", True, False)],
    ]


def test_a_numbered_heading_is_no_model_for_an_item(word: Word) -> None:
    document = Document()
    number = many_levels(document, "decimal")
    item(document, number, 0, "Costs")
    document.paragraphs[0].style = document.styles["Heading 1"]
    done = word.change(document, {"after": 1, "add": "- a"})
    assert done.code == 0, done.err
    assert word.blocks() == ["1 heading 1, numbered by Word: Costs", "2 list: a"]


def test_new_items_look_like_the_list_that_they_join(word: Word) -> None:
    document = Document()
    first, second = (many_levels(document, "decimal", kind=kind) for kind in (77, 78))
    item(document, first, 0, "A")
    document.add_paragraph("Text")
    item(document, second, 0, "B")
    document.paragraphs[2].runs[0].italic = True
    done = word.change(document, {"after": 2, "add": "1. new"})
    assert done.code == 0, done.err
    assert places(word.made())["new"] == (int(second), 0)
    assert by_text(word.made())["new"].runs[0].italic is True
