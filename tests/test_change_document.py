"""The program that changes a Word document finds the words and names what is wrong.

The documents are made here, with the pieces of a file that the library behind the
program does not know. One test in ``test_word_document.py`` runs the program in the
image of the sandbox.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from word_pieces import (
    Word,
    add,
    box,
    comment,
    field,
    link,
    looks,
    note,
    notes,
    picture,
    places,
    report,
    run,
    xml,
)


def test_the_blocks_of_a_document_are_listed(word: Word) -> None:
    done = word.change(report(), {"replace": "Yours", "with": "Yours, A"})
    assert done.code == 0, done.err
    assert word.run("new.docx").out.startswith(
        "new.docx has 13 blocks. Their texts are shown whole.\n"
    )
    assert word.blocks() == [
        "1 title: Parking fees",
        "2 heading 1: Summary",
        "3 text: The fee is 100 EUR for each place of Example Ltd.",
        "4 text: Example Ltd wants it in advance.",
        "5 heading 1: Costs",
        "6 table, 3 rows, 3 columns:",
        "    row 1: Month | Places | Euro",
        "    row 2: October | 10 | 1000",
        "    row 3: November | 12 | 1200",
        "7 empty",
        "8 heading 1: Risks",
        "9 text: Nobody parks.",
        "10 heading 2: Weather",
        "11 text: It snows.",
        "12 heading 1: End",
        "13 text: Yours, A",
        "header 1: Example Ltd, parking",
    ]


def test_a_picture_is_listed_with_what_is_said_about_it(word: Word) -> None:
    document = Document()
    for about in ({"descr": "A  car"}, {"title": "A tree"}, {}):
        document.add_picture(BytesIO(picture()))
        paragraph = document.paragraphs[-1]._p
        next(paragraph.iter(qn("wp:docPr"))).attrib.update(about)
    document.save(str(word.folder / "a.docx"))
    assert word.blocks("a.docx") == [
        "1 text: [Picture: A car]",
        "2 text: [Picture: A tree]",
        "3 text: [Picture]",
    ]


def test_a_file_that_names_what_it_lacks_can_be_changed(word: Word) -> None:
    document = Document()
    add(document, run("With a note"), note("footnote", 5))
    notes(document, "footnote", {2: "Of another text"})
    add(document, run("A field ends "), field("PAGE")[-1], run("here"))
    # Two styles that build on each other.
    for name, other in (("Quote", "Caption"), ("Caption", "Quote")):
        style = document.styles[name].element
        style.find(qn("w:basedOn")).set(qn("w:val"), other)
    document.add_paragraph("Said", style="Quote")
    done = word.change(document, {"replace": "field ends here", "with": "text"})
    assert done.code == 0, done.err
    assert word.blocks() == [
        "1 text: With a note[footnote 1]",
        "2 text: A text",
        "3 text: Said",
    ]


def test_a_long_document_is_listed_in_parts(word: Word) -> None:
    document = Document()
    for chapter in range(1, 5):
        document.add_heading(f"Chapter {chapter}", 1)
        for _ in range(40):
            document.add_paragraph("Many words stand here, " * 9)
    document.save(str(word.folder / "a.docx"))
    listed = word.run("a.docx").out
    assert len(listed.encode()) < 13_000
    head, *lines = listed.splitlines()
    assert head.endswith("Long texts are cut. --blocks 3-9 shows some of them whole.")
    assert lines[1].startswith("2 text: Many words stand here, ")
    assert lines[1].endswith("...")
    assert word.blocks("a.docx", "--blocks", "2") == [
        "2 text: " + ("Many words stand here, " * 9)
    ]
    done = word.run("a.docx", "--blocks", "1-164")
    assert len(done.out.encode()) < 13_000
    assert "[The rest does not fit. Ask for fewer blocks" in done.out
    done = word.run("a.docx", "--blocks", "3-165")
    assert (done.code, done.err) == (1, "a.docx has the blocks 1 to 164.\n")
    for _ in range(3):
        for block in list(document.element.body)[:-1]:
            document.element.body.insert(0, parse_xml(block.xml))
    document.save(str(word.folder / "a.docx"))
    head, *lines, _ = word.run("a.docx").out.splitlines()
    assert "The headings and the tables are shown." in head
    assert len(lines) == 32
    assert lines[1] == "82 heading 1: Chapter 3"


def test_a_passage_is_found_over_several_runs(word: Word) -> None:
    done = word.change(
        report(),
        {"replace": "fee is 100 EUR for each", "with": "price is 120 EUR for one"},
    )
    assert done.code == 0, done.err
    assert done.out.splitlines()[1] == (
        '1. block 3: "The fee is 100 EUR for each place of Example Ltd."'
        ' -> "The price is 120 EUR for one place of Example Ltd."'
    )
    fees = word.made().paragraphs[2]
    assert fees.text == "The price is 120 EUR for one place of Example Ltd."
    # What did not change keeps its runs, and each word the format of its place.
    assert looks(fees) == [
        ("The price", False, False),
        (" is ", False, False),
        ("120 ", True, False),
        ("EUR", True, False),
        (" for one place of Example Ltd.", False, False),
    ]
    assert {(one.font.name, one.font.size) for one in fees.runs} == {("Arial", Pt(10))}


def test_a_passage_that_stands_there_twice_needs_a_place(word: Word) -> None:
    change = {"replace": "Example Ltd", "with": "Sample Ltd"}
    done = word.change(report(), change)
    assert (done.code, done.out) == (1, "")
    assert done.err.splitlines() == [
        "Nothing was changed.",
        'Change 1: "Example Ltd" stands in 3 places: block 3, block 4, header 1. Give'
        ' more of the text around it, name the block with "in", or say "everywhere":'
        " true.",
    ]
    assert not (word.folder / "new.docx").exists()
    for place, changed in (("header 1", 0), (4, 4), ("in advance", 4), ("block 3", 3)):
        done = word.change(report(), change | {"in": place})
        assert done.code == 0, done.err
        texts = [
            word.made().sections[0].header.paragraphs[0].text,
            *(one.text for one in word.made().paragraphs),
        ]
        found = [at for at, one in enumerate(texts) if "Sample Ltd" in one]
        assert found == [changed]
    done = word.change(report(), change | {"everywhere": True})
    assert done.out.splitlines()[1:] == [
        "1. 3 places in 3 paragraphs:",
        '   block 3: "... is 100 EUR for each place of Example Ltd."'
        ' -> "... is 100 EUR for each place of Sample Ltd."',
        '   block 4: "Example Ltd wants it in advance."'
        ' -> "Sample Ltd wants it in advance."',
        '   header 1: "Example Ltd, parking" -> "Sample Ltd, parking"',
        "11 blocks are the same as before.",
    ]
    assert word.run("new.docx").out.count("Sample Ltd") == 3


def test_a_text_is_found_in_every_place_where_it_can_lie(word: Word) -> None:
    document = Document()
    document.sections[0].header.paragraphs[0].text = "WORD in a header"
    document.sections[0].footer.paragraphs[0].text = "WORD in a footer"
    letterhead = document.sections[0].header.add_table(1, 1, Cm(5))
    letterhead.cell(0, 0).text = "WORD in a letterhead"
    add(document, run("WORD in a text"))
    parts = (run("the WO"), run("RD in a link"))
    add(document, run("See "), link(document, "https://rules.example/a", *parts))
    add(document, *field(' HYPERLINK "https://a.example" ', run("WORD in a link too")))
    inside = f"<w:sdtContent>{run('WORD in a control')}</w:sdtContent>"
    add(document, run("Name: "), f"<w:sdt><w:sdtPr/>{inside}</w:sdt>")
    add(document, f'<w:smartTag w:element="a">{run("WORD in a tag")}</w:smartTag>')
    add(document, box("WORD in a box"))
    add(document, run("Notes"), note("footnote", 2), note("endnote", 3))
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "WORD in a cell"
    table.cell(0, 0).add_table(rows=1, cols=1).cell(0, 0).text = "WORD in a table"
    around = f"<w:p>{run('WORD in a block of a control')}</w:p>"
    around = f"<w:sdt><w:sdtPr/><w:sdtContent>{around}</w:sdtContent></w:sdt>"
    document.add_paragraph()._p.addnext(xml(around))
    notes(document, "footnote", {2: "WORD in a footnote"})
    notes(document, "endnote", {3: "WORD in an endnote"})
    done = word.change(
        document, {"replace": "WORD", "with": "THING", "everywhere": True}
    )
    assert done.code == 0, done.err
    assert "1. 14 places in 14 paragraphs:" in done.out
    assert "The link there still leads to https://rules.example/a." in done.out
    everything = b"".join(word.file().values())
    # Word writes the text of a box twice.
    assert (everything.count(b"WORD"), everything.count(b"THING")) == (0, 15)
    listed = "\n".join(word.blocks())
    assert listed.count("THING in a") == 14


@pytest.mark.parametrize(
    ("parts", "why"),
    [
        (field(" TITLE ", run("The WORD")), "in a field that Word fills by itself"),
        (
            [f'<w:fldSimple w:instr=" DATE ">{run("The WORD")}</w:fldSimple>'],
            "in a field that Word fills by itself",
        ),
        (
            [f'<w:ins w:id="9" w:author="A">{run("The WORD")}</w:ins>'],
            "in a change that nobody has accepted yet",
        ),
        (
            [
                '<w:sdt><w:sdtPr><w:dataBinding w:xpath="/a"/></w:sdtPr>'
                f"<w:sdtContent>{run('The WORD')}</w:sdtContent></w:sdt>"
            ],
            "in a field that shows a property of the file",
        ),
    ],
)
def test_a_text_that_has_to_stay_is_named(
    parts: list[str], why: str, word: Word
) -> None:
    document = report()
    add(document, run("Look: "), *parts)
    change = {"replace": "WORD", "with": "THING"}
    done = word.change(document, change)
    assert done.code == 1
    assert f'"WORD" stands {why}: block 14. The program leaves that alone.' in done.err
    # The words beside it change, and those that lie in both places do not.
    assert word.change(document, {"block": 14, "text": "See: The WORD"}).code == 0
    done = word.change(document, {"replace": "Look: The", "with": "See: A"})
    assert f"stands {why}: block 14" in done.err
    document.add_paragraph("A second WORD")
    done = word.change(document, change | {"everywhere": True})
    assert done.code == 0, done.err
    assert f"   Left alone {why}: block 14." in done.out
    # Word fills a field by itself, so the other place is the one that is meant. A
    # change that nobody has accepted is a place like any other.
    is_second = "nobody has accepted" in why
    assert word.change(document, change).code == is_second


def test_deleted_text_and_comments_are_named(word: Word) -> None:
    document = report()
    gone = run("The WORD ", name="delText")
    add(document, f'<w:del w:id="8" w:author="A">{gone}</w:del>', run("stays"))
    add(document, run("Remark"), note("comment", 5))
    comment(document, 5, "A remark on THAT")
    done = word.change(document, {"replace": "The WORD", "with": "x"})
    assert '"The WORD" does not stand in the document. It was deleted in a' in done.err
    done = word.change(document, {"replace": "on THAT", "with": "x"})
    assert (
        "in a comment, which belongs to the person who wrote it: comment 1" in done.err
    )
    done = word.change(document, {"remove": 14})
    assert "   Changes that nobody had accepted yet went with them." in done.out


def test_words_that_are_not_there_get_a_hint(word: Word) -> None:
    for words, why in (
        (
            "The fee is 100 Euro",
            'Block 3 has "The fee is 100 E" and goes on with "UR for each place of'
            ' Example L...".',
        ),
        ("Nobody parks.\n\nWeather", "A passage lies inside of one paragraph."),
        ("Zeppelin", '"Zeppelin" does not stand in the document.\n'),
    ):
        done = word.change(report(), {"replace": words, "with": "x"})
        assert done.code == 1
        assert why in done.err


def test_signs_that_look_alike_are_taken_for_equal(word: Word) -> None:
    document = Document()
    document.add_paragraph(
        "He said \u201eno\u201c\u00a0\u2013 it\u2019s the co\u00adoperation."
    )
    done = word.change(
        document,
        {
            "replace": 'He said "no" - it\'s the cooperation',
            "with": 'He said "yes" - it\'s a cooperation',
        },
    )
    assert done.code == 0, done.err
    # The signs of the document stay where the text does not change.
    assert word.made().paragraphs[0].text == (
        "He said \u201eyes\u201c\u00a0\u2013 it\u2019s a co\u00adoperation."
    )
    document.paragraphs[0].text = "\u201eNo\u201c, he said."
    done = word.change(document, {"block": 1, "text": '"Yes", they said.'})
    assert done.code == 0, done.err
    assert word.made().paragraphs[0].text == "\u201eYes\u201c, they said."
    done = word.change(document, {"replace": '"No", he', "with": '"Yes", they'})
    assert word.made().paragraphs[0].text == "\u201eYes\u201c, they said."
    document.paragraphs[0].text = "It is 100\u00a0EUR a\u00a0day."
    done = word.change(document, {"block": 1, "text": "It is 100 EUR a week."})
    assert word.made().paragraphs[0].text == "It is 100\u00a0EUR a\u00a0week."


def test_words_that_word_fills_in_hide_no_others(word: Word) -> None:
    document = Document()
    add(document, *field(" TITLE ", run("Ada's plan")))
    document.add_paragraph("It is Ada\u2019s plan.")
    done = word.change(document, {"replace": "Ada's plan", "with": "Ada's idea"})
    assert done.code == 0, done.err
    assert word.made().paragraphs[1].text == "It is Ada\u2019s idea."


def test_what_is_no_text_keeps_its_place(word: Word) -> None:
    document = Document()
    add(document, run("In advance"), note("footnote", 2), run(" and in full."))
    notes(document, "footnote", {2: "Since 2025."})
    done = word.change(document, {"replace": "In advance and in", "with": "Before in"})
    assert done.code == 0, done.err
    assert word.blocks()[0] == "1 text: Before[footnote 1] in full."
    change = {"replace": "advance[footnote 1] and", "with": "cash[footnote 1] or"}
    done = word.change(document, change)
    assert done.code == 0, done.err
    assert word.blocks()[0] == "1 text: In cash[footnote 1] or in full."
    for text in ("Before and in full.", "[footnote 1]Before[footnote 1] in full."):
        done = word.change(document, {"block": 1, "text": text})
        assert done.code == 1
        assert "is no text" in done.err
    done = word.change(document, {"block": 1, "text": "Later[footnote 1], in part."})
    assert done.code == 0, done.err
    assert word.blocks() == [
        "1 text: Later[footnote 1], in part.",
        "footnote 1: Since 2025.",
    ]


def test_nothing_empty_stays_where_words_go(word: Word) -> None:
    document = Document()
    parts = (run("One "), run("two", "<w:b/>"), "<w:r><w:t>three</w:t><w:br/></w:r>")
    add(document, *parts, run("four"))
    done = word.change(
        document, {"replace": "three", "with": ""}, {"replace": "two", "with": ""}
    )
    assert done.code == 0, done.err
    left = [one.text for one in word.made().paragraphs[0].runs]
    assert left == ["One ", "\n", "four"]


def test_a_new_text_can_break_a_line(word: Word) -> None:
    document = Document()
    document.add_paragraph().add_run("One, two").italic = True
    done = word.change(document, {"block": 1, "text": "One,\n\ttwo  or"})
    assert done.code == 0, done.err
    paragraph = word.made().paragraphs[0]
    assert paragraph.text == "One,\n\ttwo  or"
    assert all(one.italic for one in paragraph.runs)
    assert word.change(None, {"replace": "One,\n\ttwo", "with": "Two"}).code == 0
    assert word.made().paragraphs[0].text == "Two  or"
    assert word.change(None, {"block": 1, "text": ""}).code == 0
    assert word.blocks() == ["1 empty"]
    assert word.change(None, {"block": 1, "text": "New"}).code == 0
    assert word.made().paragraphs[0].text == "New"


def test_a_filled_control_loses_its_hint(word: Word) -> None:
    document = Document()
    hint = run("Click here", '<w:rStyle w:val="PlaceholderText"/>')
    about = "<w:sdtPr><w:showingPlcHdr/><w:text/></w:sdtPr>"
    add(document, f"<w:sdt>{about}<w:sdtContent>{hint}</w:sdtContent></w:sdt>")
    for words in ("Ada", "Click here twice"):
        assert word.change(document, {"block": 1, "text": words}).code == 0
        assert word.made().element.body.xpath("string(w:p)") == words
        text = word.file()["word/document.xml"]
        assert b"showingPlcHdr" not in text and b"PlaceholderText" not in text


def test_a_heading_is_known_by_the_name_of_its_style(word: Word) -> None:
    document = report()
    for level in (1, 2):
        look: Any = document.styles[f"Heading {level}"].element.pPr
        look.remove(look.find(qn("w:outlineLvl")))
    document.save(str(word.folder / "a.docx"))
    headings = [one for one in word.blocks("a.docx") if " heading " in one]
    assert headings == [
        *("2 heading 1: Summary", "5 heading 1: Costs", "8 heading 1: Risks"),
        *("10 heading 2: Weather", "12 heading 1: End"),
    ]


def test_all_places_are_those_before_the_change(word: Word) -> None:
    done = word.change(
        report(),
        {"after": 12, "add": "At the end.\n\nAnd more."},
        {"table": 6, "row": 3, "column": 3, "text": "1440"},
        {"remove": 10, "chapter": True},
        {"after": 4, "add": "Behind 4."},
        {"replace": "100 EUR", "with": "120 EUR"},
        {"after": "Risks", "add": "Behind the heading."},
        {"after": 0, "add": "In front."},
        {"after": 4, "add": "Behind 4 too."},
        {"after": 8, "chapter": True, "add": "Behind the chapter."},
        {"replace": "for each place", "with": "for one place", "in": 3},
        {"block": "Yours", "text": "Sincerely yours"},
        {"table": 6, "after": 3, "add": [["December", "13", 1560]]},
    )
    assert done.code == 0, done.err
    assert word.blocks() == [
        "1 text: In front.",
        "2 title: Parking fees",
        "3 heading 1: Summary",
        "4 text: The fee is 120 EUR for one place of Example Ltd.",
        "5 text: Example Ltd wants it in advance.",
        "6 text: Behind 4.",
        "7 text: Behind 4 too.",
        "8 heading 1: Costs",
        "9 table, 4 rows, 3 columns:",
        "    row 1: Month | Places | Euro",
        "    row 2: October | 10 | 1000",
        "    row 3: November | 12 | 1440",
        "    row 4: December | 13 | 1560",
        "10 empty",
        "11 heading 1: Risks",
        "12 text: Behind the heading.",
        "13 text: Nobody parks.",
        "14 text: Behind the chapter.",
        "15 heading 1: End",
        "16 text: At the end.",
        "17 text: And more.",
        "18 text: Sincerely yours",
        "header 1: Example Ltd, parking",
    ]
    assert done.out.splitlines()[-2:] == [
        "8 blocks are the same as before.",
        "It has 18 blocks now. List them before you name one again.",
    ]


def test_one_wrong_change_stops_all_of_them(word: Word) -> None:
    done = word.change(
        report(),
        {"replace": "100 EUR", "with": "120 EUR"},
        {"replace": "Zeppelin", "with": "x"},
        {"remove": 12},
        {"find": "Yours", "with": "x"},
        {"after": 77, "add": "x"},
    )
    assert (done.code, done.out) == (1, "")
    assert done.err.splitlines() == [
        "Nothing was changed.",
        'Change 2: "Zeppelin" does not stand in the document.',
        "Change 4: There is no change with find + with.",
        "Change 5: There is no block 77. The last one is 13.",
        "These changes exist: replace + with (in, everywhere); block + text; table +"
        " row + column + text; table + after + add; table + remove; after + add"
        " (chapter, like); remove (chapter).",
    ]
    assert not (word.folder / "new.docx").exists()


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        (
            [{"replace": "100 EUR", "with": "1"}, {"replace": "is 100", "with": "2"}],
            "Changes 1 and 2 work on the same words in block 3.",
        ),
        (
            [{"block": 4, "text": "x"}, {"remove": [3, 5]}],
            "Change 1 works on what change 2 removes.",
        ),
        (
            [
                {"table": 6, "row": 2, "column": 1, "text": "x"},
                {"table": 6, "remove": 2},
            ],
            "Change 1 works on what change 2 removes.",
        ),
        (
            [{"table": 6, "after": 2, "add": [["", "", ""]]}, {"remove": 6}],
            "Change 1 works on what change 2 removes.",
        ),
        (
            [{"table": 6, "remove": 2}, {"remove": 6}],
            "Change 1 works on what change 2 removes.",
        ),
        (
            [{"table": 6, "remove": [1, 2]}, {"table": 6, "remove": 3}],
            "The changes would leave no row of table 6.",
        ),
        ([{"remove": [1, 13]}], "The changes would leave an empty document."),
    ],
)
def test_changes_that_speak_against_each_other_are_named(
    changes: list[object], why: str, word: Word
) -> None:
    done = word.change(report(), *changes)
    assert (done.code, done.err) == (1, f"Nothing was changed.\n{why}\n")


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"replace": " ", "with": "x"}, '"replace" is empty.'),
        ({"replace": "parks", "with": "parks"}, "The new text is the same"),
        ({"replace": "parks", "with": "**parks**"}, "The new text is plain, so **"),
        ({"replace": "parks", "with": "a\n\nb"}, 'A new paragraph is made with "add".'),
        ({"replace": "parks", "with": None}, '"with" is no text.'),
        ({"replace": "parks", "with": "a\x00"}, "a sign that a document cannot hold"),
        ({"replace": "parks", "with": "x", "everywhere": 1}, "is true or false"),
        ({"replace": "parks", "with": "x", "in": "Ltd"}, "stands in 2 blocks: block 3"),
        (
            {"replace": "parks", "with": "x", "in": "parking"},
            '"parking" does not stand in a block.',
        ),
        ({"block": 6, "text": "x"}, 'Name "table", "row" and "column".'),
        ({"block": True, "text": "x"}, "True names no block. Give its number."),
        (
            {"table": 3, "row": 1, "column": 1, "text": "x"},
            "The document has these: 6.",
        ),
        ({"table": 6, "row": "a", "column": 1, "text": "x"}, '"row" is no number.'),
        ({"table": 6, "after": 4, "add": [["x"]]}, "The table has the rows 1 to 3."),
        (
            {"table": 6, "after": 3, "add": [["x"]]},
            "A row has 3 cells there and not 1.",
        ),
        ({"table": 6, "after": 3, "add": ["x"]}, "each row a list of texts"),
        ({"block": 9, "text": "Nobody parks."}, "Block 9 says that already."),
        ({"table": 6, "after": 3, "add": [["", 1, 1.5]]}, "1.5 stands without quotes."),
        ({"table": 6, "remove": [2, 4]}, "The table has the rows 1 to 3."),
        ({"table": 6, "remove": [1, 2, 3]}, "or the first and the last"),
        ({"remove": [5, 4]}, "The first block stands behind the last one."),
        ({"remove": 9, "chapter": True}, "Block 9 is no heading of a chapter."),
        ({"after": 9, "add": "x", "like": 6}, '"like" names a paragraph and no table.'),
        ({"after": 9, "add": " \n"}, "The text to add is empty."),
        ({"after": 9, "add": "![a](b.png)"}, "There is no picture b.png, line 1."),
        (["replace"], "It says nothing that could change."),
    ],
)
def test_a_change_that_cannot_be_made_says_why(
    change: object, why: str, word: Word
) -> None:
    done = word.change(report(), change)
    assert (done.code, done.out) == (1, "")
    assert done.err.startswith("Nothing was changed.\nChange 1: ")
    assert why in done.err


def test_files_that_do_not_fit_are_named(word: Word) -> None:
    report().save(str(word.folder / "a.docx"))
    (word.folder / "b.docx").write_bytes(b"\xd0\xcf\x11\xe0 old")
    (word.folder / "c.docx").write_bytes(b"no archive")
    texts = {"a.json": '[{"remove": 9}]', "b.json": "[1,]", "c.json": "[]"}
    for name, text in texts.items():
        (word.folder / name).write_text(text)
    (word.folder / "d.json").write_bytes(b'["\xff"]')
    for arguments, why in (
        (("b.docx",), "protected with a password, or it is of the old kind .doc"),
        (("c.docx",), "The document cannot be opened as a .docx."),
        (("d.docx",), "d.docx cannot be read: No such file or directory."),
        (("a.docx", "e.json", "x.docx"), "e.json cannot be read"),
        (("a.docx", "b.json", "x.docx"), "b.json is no JSON: "),
        (("a.docx", "c.json", "x.docx"), "c.json holds no list of changes."),
        (("a.docx", "d.json", "x.docx"), "d.json is no text in UTF-8."),
        (("a.docx", "a.json", "x.doc"), "does not end in .docx: x.doc"),
        (("a.docx", "a.json", "a.docx"), "The document stays as it is."),
        (("a.docx", "a.json", "none/x.docx"), "none/x.docx cannot be written"),
    ):
        done = word.run(*arguments)
        assert (done.code, done.out) == (1, "")
        assert why in done.err.replace("\\", "/")
    with pytest.raises(SystemExit):
        word.run("a.docx", "a.json")
    with pytest.raises(SystemExit):
        word.run("a.docx", "--blocks", "a-b")
    # One change needs no list around it.
    (word.folder / "a.json").write_text('{"remove": 9}')
    assert word.run("a.docx", "a.json", "x.docx").code == 0


def test_a_document_changes_again_and_again(word: Word) -> None:
    document = report()
    for number in range(1, 6):
        done = word.change(
            document if number == 1 else None,
            {"replace": "Nobody parks", "with": f"Nobody parks, {number}"},
            {"after": "Yours", "add": f"- point {number}"},
            {"table": 6, "after": 3, "add": [[f"Month {number}", "1", "2"]]},
        )
        assert done.code == 0, done.err
    listed = word.blocks()
    assert "9 text: Nobody parks, 5, 4, 3, 2, 1." in listed
    assert "6 table, 8 rows, 3 columns:" in listed
    assert [one for one in listed if " list: " in one] == [
        f"{19 - number} list: point {number}" for number in (5, 4, 3, 2, 1)
    ]
    # They are all in one list, also after the file was opened anew.
    numbers = {
        list_of
        for text, (list_of, _) in places(word.made()).items()
        if text.startswith("point")
    }
    assert len(numbers) == 1


def test_text_beside_what_is_no_text_finds_its_place(word: Word) -> None:
    document = Document()
    high = '<w:rStyle w:val="FootnoteReference"/><w:i/>'
    mark = f'<w:r><w:rPr>{high}</w:rPr><w:footnoteReference w:id="2"/></w:r>'
    add(document, mark)
    notes(document, "footnote", {2: "Since 2025."})
    add(document, *field(" DATE ", run("today")), run(" gone"))
    address = "https://a.example"
    add(document, run("See "), link(document, address, run("this")), run("."))
    add(document, run("a"), "<w:r><w:tab/></w:r>", run("b"))
    add(document, run("Until "), *field(" DATE ", run("today")))
    add(document, "<w:r><w:t>one</w:t><w:tab/><w:t>two</w:t></w:r>", run(" three"))
    done = word.change(
        document,
        {"block": 1, "text": "Before[footnote 1]"},
        {"replace": "See this", "with": "None"},
        {"replace": "a\tb", "with": "a - b"},
        {"block": 2, "text": "On today"},
        {"block": 5, "text": "Until today, then"},
        {"replace": "one\ttwo ", "with": ""},
    )
    assert done.code == 0, done.err
    assert [one.partition(": ")[2] for one in word.blocks()] == [
        *("Before[footnote 1]", "On today", "None.", "a - b", "Until today, then"),
        *("three", "Since 2025."),
    ]
    text = word.made().paragraphs[0].runs[0]
    assert (text.text, text.italic) == ("Before", True)
    assert text.style is not None and text.style.name == "Default Paragraph Font"
    files = b"".join(word.file().values())
    # The words stand on the line and not above it, as the sign of the note does.
    assert files.count(b"FootnoteReference") == 1
    # A link without a word is gone, with its address.
    assert b"<w:hyperlink" not in files and address.encode() not in files
    # What stands behind a field is no part of it. Word would write over it there.
    assert word.change(None, {"replace": ", then", "with": "."}).code == 0
    done = word.change(document, {"block": 1, "text": "[footnote 1]Behind"})
    assert done.code == 0, done.err
    assert word.blocks()[0] == "1 text: [footnote 1]Behind"


def test_a_symbol_of_a_font_is_no_text(word: Word) -> None:
    document = Document()
    sign = '<w:r><w:sym w:font="Wingdings" w:char="F0E0"/></w:r>'
    add(document, run("A "), sign, run(" B"))
    math = "<m:oMath><m:r><m:t>a+b</m:t></m:r></m:oMath>"
    add(document, math, run(" is "), "<w:r><w:noBreakHyphen/></w:r>", run("1"))
    done = word.change(document, {"replace": "is -1", "with": "is -2"})
    assert done.code == 0, done.err
    assert word.blocks() == ["1 text: A [symbol] B", "2 text: [Formula: a+b] is -2"]


def test_a_passage_in_many_places_is_not_listed_in_full(word: Word) -> None:
    document = Document()
    for number in range(30):
        document.add_paragraph(f"The WORD {number}, and the WORD again")
    done = word.change(document, {"replace": "WORD", "with": "x"})
    assert '"WORD" stands in 60 places: block 1 (2 times), block 2 ' in done.err
    assert "more. Give more of the text" in done.err
    done = word.change(document, {"replace": "WORD", "with": "x", "everywhere": True})
    assert done.code == 0, done.err
    assert "1. 60 places in 30 paragraphs:" in done.out
    assert "   All of them: block 1, block 2, block 3, " in done.out
    assert len(done.out.splitlines()) < 20


def test_a_box_whose_copies_differ_changes_in_one(word: Word) -> None:
    head, middle, older = box("A new box").partition("<mc:Fallback>")
    for other in (
        older.replace(">A n<", ">An old n<"),
        older.replace("<w:p>", f"<w:p>{run('An old n')}</w:p><w:p>"),
    ):
        document = Document()
        add(document, head + middle + other)
        done = word.change(document, {"replace": "A new", "with": "Another new"})
        assert done.code == 0, done.err
        text = word.file()["word/document.xml"]
        assert text.count(b"Another") == 1 and b"An old n" in text


def test_an_embedded_file_is_named(word: Word) -> None:
    document = Document()
    document.add_paragraph("Text")
    document.element.body.insert(0, xml('<w:altChunk r:id="rId99"/>'))
    done = word.change(document, {"block": 1, "text": "New"})
    assert done.code == 0, done.err
    assert word.blocks()[-1].startswith("Another file is embedded in the text.")


def test_a_text_in_the_changes_can_go_over_several_lines(word: Word) -> None:
    report().save(str(word.folder / "a.docx"))
    changes = '[{"after": 13, "add": "One\n\n\tTwo\r\n\r\nThree"}]'
    (word.folder / "a.json").write_bytes(changes.encode())
    done = word.run("a.docx", "a.json", "new.docx")
    assert done.code == 0, done.err
    assert [one.partition(": ")[2] for one in word.blocks()[-4:-1]] == [
        *("One", "Two", "Three"),
    ]
