"""How the program changes the tables of a Word document."""

from __future__ import annotations

import pytest
from docx import Document
from docx.document import Document as WordDocument
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from word_pieces import (
    Word,
    looks,
    report,
    sections,
    xml,
)


def joined_table(document: WordDocument) -> None:
    """Add a table of five rows with cells that reach over rows and columns."""
    table = document.add_table(rows=5, cols=3)
    for at, cell in enumerate(one for row in table.rows for one in row.cells):
        cell.text = str(at)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "both"
    table.cell(1, 0).merge(table.cell(2, 0)).text = "two rows"
    document.add_paragraph("Behind")


def test_joined_cells_count_once(word: Word) -> None:
    document = Document()
    table = document.add_table(rows=3, cols=3)
    for number, row in enumerate(table.rows, 1):
        for column, cell in enumerate(row.cells, 1):
            cell.text = f"{number}{column}"
    table.cell(0, 0).merge(table.cell(0, 1)).text = "wide"
    table.cell(1, 2).merge(table.cell(2, 2)).text = "tall"
    table.cell(2, 0).add_table(rows=1, cols=2).cell(0, 1).text = "inner"
    done = word.change(document, {"table": 1, "row": 2, "column": 3, "text": "high"})
    assert done.code == 0, done.err
    assert word.blocks() == [
        "1 table, 3 rows, 3 columns:",
        "    row 1: wide | ← | 13",
        "    row 2: 21 | 22 | high",
        "    row 3: 31 / [table: | inner] | 32 | ↑",
        "← and ↑ belong to the joined cell on the left or above.",
    ]
    done = word.change(None, {"replace": "inner", "with": "within"})
    assert 'block 1 row 3 column 1: "inner" -> "within"' in done.out
    for row, column, why in (
        (3, 3, "It begins in row 2, column 3. Name that place."),
        (1, 2, "It begins in row 1, column 1. Name that place."),
        (4, 1, "The table has 3 rows and 3 columns."),
    ):
        change = {"table": 1, "row": row, "column": column, "text": "x"}
        assert why in word.change(document, change).err


def test_the_paragraphs_of_a_cell_change_line_by_line(word: Word) -> None:
    document = Document()
    cell = document.add_table(rows=1, cols=2).cell(0, 0)
    cell.text = "one"
    cell.add_paragraph("two").runs[0].bold = True
    cell.add_paragraph("three")
    place = {"table": 1, "row": 1, "column": 1}
    done = word.change(document, place | {"text": "one\n2"})
    assert done.code == 0, done.err
    assert '1. block 1 row 1 column 1: "one / two / three" -> "one 2"' in done.out
    paragraphs = word.made().tables[0].cell(0, 0).paragraphs
    assert [looks(one) for one in paragraphs] == [
        [("one", False, False)],
        [("2", True, False)],
    ]
    assert "says that already" in word.change(None, place | {"text": "one\n2"}).err
    document.save(str(word.folder / "new.docx"))
    assert word.change(None, place | {"text": "a\nb\nc\nd"}).code == 0
    paragraphs = word.made().tables[0].cell(0, 0).paragraphs
    assert [one.text for one in paragraphs] == ["a", "b", "c\nd"]
    # A table in a cell needs a paragraph behind it.
    cell.add_table(rows=1, cols=1)
    document.save(str(word.folder / "new.docx"))
    assert word.change(None, place | {"text": 7}).code == 0
    left = word.made().tables[0].cell(0, 0)
    assert [one.text for one in left.paragraphs] == ["7", ""]
    assert left._tc[-1].tag == qn("w:p")
    cell._tc[:] = [one for one in cell._tc if one.tag == qn("w:tbl")]
    done = word.change(document, place | {"text": "x"})
    assert "The cell holds a table and no text of its own." in done.err


def test_rows_come_and_go(word: Word) -> None:
    document = report()
    table = document.tables[0]
    table.rows[2].cells[0].paragraphs[0].runs[0].bold = True
    head = table.rows[0]._tr.get_or_add_trPr()
    head.append(xml("<w:tblHeader/>"))
    for row in table.rows:
        row.height, row.height_rule = Pt(20), WD_ROW_HEIGHT_RULE.EXACTLY
    done = word.change(
        document,
        {"table": 6, "after": 1, "add": [["September", 9, "900,50"]]},
        {"table": 6, "after": 3, "add": [["December", "", "1500"], ["Sum", "", ""]]},
        {"table": 6, "remove": 2},
    )
    assert done.code == 0, done.err
    assert done.out.splitlines()[1:4] == [
        "1. block 6, added behind row 1: September | 9 | 900,50",
        "2. block 6, added behind row 3: December | | 1500; Sum | |",
        '3. block 6, removed row 2 "October | 10 | 1000"',
    ]
    made = word.made().tables[0]
    assert [[cell.text for cell in row.cells] for row in made.rows] == [
        ["Month", "Places", "Euro"],
        ["September", "9", "900,50"],
        ["November", "12", "1200"],
        ["December", "", "1500"],
        ["Sum", "", ""],
    ]
    # A new row looks like the rows of the values and is no head.
    heads = [one._tr.find(f".//{qn('w:tblHeader')}") is not None for one in made.rows]
    assert heads == [True, False, False, False, False]
    # Its height can grow with its text.
    assert {row.height for row in made.rows} == {Pt(20)}
    exact = [row.height_rule == WD_ROW_HEIGHT_RULE.EXACTLY for row in made.rows]
    assert exact == [True, False, True, False, False]


def test_a_new_row_looks_like_the_one_in_front_of_it(word: Word) -> None:
    document = report()
    for row, colour in zip(document.tables[0].rows, ("AA", "BB", "CC"), strict=True):
        for cell in row.cells:
            shade = f'<w:shd w:val="clear" w:fill="{colour * 3}"/>'
            cell._tc.get_or_add_tcPr().append(xml(shade))
    row = [["a", "b", "c"]]
    done = word.change(
        document, *({"table": 6, "after": at, "add": row} for at in (1, 3))
    )
    assert done.code == 0, done.err
    fills = [
        one.cells[0]._tc.tcPr.find(qn("w:shd")).get(qn("w:fill"))[:2]
        for one in word.made().tables[0].rows
    ]
    # Behind the head it is the first row of the values.
    assert fills == ["AA", "BB", "BB", "CC", "CC"]


def test_a_new_row_keeps_what_its_neighbour_says_against_the_table(word: Word) -> None:
    document = report()
    for number, row in enumerate(document.tables[0].rows):
        own = (
            f'<w:tblPrEx><w:tblW w:w="9000" w:type="dxa"/><w:tblCellMar><w:top w:w="'
            f'{number}" w:type="dxa"/></w:tblCellMar><w:tblPrExChange w:id="9"'
            ' w:author="A"><w:tblPrEx/></w:tblPrExChange></w:tblPrEx>'
        )
        row._tr.insert(0, xml(own))
        row._tr.get_or_add_trPr()
    more = "| a | b |\n|---|---|\n| 1 | 2 |"
    done = word.change(
        document,
        {"table": 6, "after": 2, "add": [["a", "b", "c"]]},
        {"after": 6, "add": more},
    )
    assert done.code == 0, done.err
    changed, new = word.made().tables[:2]
    tops = [
        row._tr.find(f"{qn('w:tblPrEx')}//{qn('w:top')}").get(qn("w:w"))
        for row in changed.rows
    ]
    assert tops == ["0", "1", "1", "2"]
    # It stands in front of the other settings of the row.
    row = changed.rows[2]._tr
    assert row[0].tag == qn("w:tblPrEx")
    assert [one.tag for one in row[0]] == [qn("w:tblW"), qn("w:tblCellMar")]
    # A new table that looks like this one has a width of its own.
    assert [[one.tag for one in row._tr[0]] for row in new.rows] == [
        [qn("w:tblCellMar")]
    ] * 2


def test_a_row_behind_an_empty_one_looks_as_that_was_meant_to(word: Word) -> None:
    document = Document()
    table = document.add_table(rows=2, cols=1)
    table.cell(0, 0).text = "Name"
    # Word notes there how the first words of the cell would look.
    look = table.cell(1, 0).paragraphs[0]._p.get_or_add_pPr()
    look.append(xml("<w:rPr><w:b/></w:rPr>"))
    done = word.change(document, {"table": 1, "after": 2, "add": [["Ada"]]})
    assert done.code == 0, done.err
    assert looks(word.made().tables[0].cell(2, 0).paragraphs[0]) == [
        ("Ada", True, False)
    ]


def test_joined_cells_stay_whole(word: Word) -> None:
    document = Document()
    joined_table(document)
    for change, why in (
        (
            {"table": 1, "remove": 2},
            "A joined cell reaches from these rows into row 3.",
        ),
        (
            {"table": 1, "after": 2, "add": [["x", "y", "z"]]},
            "In column 1 a joined cell",
        ),
        ({"table": 1, "row": 6, "column": 1, "text": "x"}, "There is no row 6"),
        ({"table": 1, "row": 1, "column": 4, "text": "x"}, "5 rows and 3 columns"),
    ):
        assert why in word.change(document, change).err
    table = document.tables[0]
    table.cell(3, 2).merge(table.cell(4, 2)).text = "at the side"
    done = word.change(document, {"table": 1, "after": 4, "add": [["x", "y", "z"]]})
    assert "In column 3 a joined cell reaches across that place." in done.err
    done = word.change(
        document,
        {"table": 1, "after": 2, "add": [["", "y", "z"]]},
        {"table": 1, "after": 3, "add": [["new", "y", "z"]]},
        {"table": 1, "row": 2, "column": 1, "text": "three rows"},
    )
    assert done.code == 0, done.err
    listed = [one.strip() for one in word.blocks()[1:8]]
    assert listed == [
        "row 1: both | ← | 2",
        "row 2: three rows | 4 | 5",
        "row 3: ↑ | y | z",
        "row 4: ↑ | 7 | 8",
        "row 5: new | y | z",
        "row 6: 9 | 10 | at the side",
        "row 7: 12 | 13 | ↑",
    ]
    done = word.change(document, {"table": 1, "remove": [2, 3]})
    assert done.code == 0, done.err
    assert len(word.made().tables[0].rows) == 3


def test_a_row_can_begin_further_right(word: Word) -> None:
    document = Document()
    table = document.add_table(rows=3, cols=3)
    for at, cell in enumerate(one for row in table.rows for one in row.cells):
        cell.text = str(at)
    row = table.rows[1]._tr
    row.remove(row.tc_lst[0])
    row.get_or_add_trPr().append(xml('<w:gridBefore w:val="1"/>'))
    done = word.change(document, {"table": 1, "row": 2, "column": 3, "text": "x"})
    assert done.code == 0, done.err
    assert word.blocks()[2] == "    row 2:  | 4 | x"
    done = word.change(document, {"table": 1, "row": 2, "column": 1, "text": "x"})
    assert "Row 2 has no cell in column 1." in done.err
    done = word.change(document, {"table": 1, "after": 3, "add": [[1, 2, 3]]})
    assert done.code == 0, done.err
    assert word.blocks()[-1] == "    row 4: 1 | 2 | 3"


def test_two_tables_do_not_touch(word: Word) -> None:
    document = Document()
    for text in ("a", "b"):
        document.add_table(rows=1, cols=1).cell(0, 0).text = text
        document.add_paragraph(f"Behind {text}")
    done = word.change(document, {"remove": 2})
    assert done.code == 0, done.err
    kinds = [one.partition(":")[0] for one in word.blocks()]
    assert kinds == [
        "1 table, 1 rows, 1 columns",
        "    row 1",
        "2 empty",
        "3 table, 1 rows, 1 columns",
        "    row 1",
        "4 text",
    ]
    done = word.change(document, {"after": 1, "add": "| x |\n|---|\n| y |"})
    assert done.code == 0, done.err
    kinds = [one.partition(",")[0] for one in word.blocks() if one[0] != " "]
    assert kinds[:5] == ["1 table", "2 empty", "3 table", "4 empty", "5 text: Behind a"]


def test_a_new_table_looks_like_the_one_there(word: Word) -> None:
    document = report()
    table = document.tables[0]
    table.autofit = False
    width = table._tbl.tblPr.find(qn("w:tblW"))
    width.set(qn("w:w"), "6000")
    width.set(qn("w:type"), "dxa")
    for column in table._tbl.tblGrid:
        column.set(qn("w:w"), "2000")
    for number, row in enumerate(table.rows):
        for cell in row.cells:
            colour = "FFFF00" if number == 0 else "EEEEEE"
            shade = f'<w:shd w:val="clear" w:fill="{colour}"/>'
            cell._tc.get_or_add_tcPr().append(xml(shade))
            cell.paragraphs[0].runs[0].font.name = "Georgia"
    done = word.change(
        document,
        {"after": 9, "add": "| Day | Sum |\n|:--|--:|\n| **1** | 2 |\n| 3 | 4 |"},
        {"after": 11, "add": "| a | b | c | d |\n|---|---|---|---|\n| 1 | 2 | 3 | 4 |"},
    )
    assert done.code == 0, done.err
    first, second = word.made().tables[1:]
    for one in (first, second):
        assert one.style is not None and one.style.name == "Light Grid Accent 1"
        fills = [
            {cell._tc.tcPr.find(qn("w:shd")).get(qn("w:fill")) for cell in row.cells}
            for row in one.rows
        ]
        assert fills == [{"FFFF00"}] + [{"EEEEEE"}] * (len(one.rows) - 1)
        fonts = {
            run.font.name
            for row in one.rows
            for cell in row.cells
            for run in cell.paragraphs[0].runs
        }
        assert fonts == {"Georgia"}
    assert [[cell.text for cell in row.cells] for row in first.rows] == [
        *(["Day", "Sum"], ["1", "2"], ["3", "4"]),
    ]
    # Bold and the side come from the text, and the width from the table there.
    assert first.cell(1, 0).paragraphs[0].runs[0].bold is True
    assert first.cell(1, 1).paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT
    widths = [
        sum(int(column.get(qn("w:w"))) for column in one._tbl.tblGrid)
        for one in (first, second)
    ]
    assert widths[0] == pytest.approx(6000, abs=5)
    assert widths[1] == pytest.approx(8000, abs=5)


def test_a_first_table_has_the_letters_of_the_text(word: Word) -> None:
    document = Document()
    document.add_paragraph("Text").runs[0].font.name = "Arial"
    done = word.change(document, {"after": 1, "add": "| a |\n|---|\n| 1 |"})
    assert done.code == 0, done.err
    letters = [one.paragraphs[0].runs[0] for one in word.made().tables[0]._cells]
    assert [one.font.name for one in letters] == ["Arial", "Arial"]
    assert [bool(one.bold) for one in letters] == [True, False]


def test_the_head_of_a_new_table_is_plain_where_the_others_are(word: Word) -> None:
    document = Document()
    for cell in document.add_table(rows=2, cols=2)._cells:
        cell.text = "x"
    document.add_paragraph("Text")
    done = word.change(document, {"after": 2, "add": "| a | b |\n|---|---|\n| 1 | 2 |"})
    assert done.code == 0, done.err
    head = word.made().tables[1].rows[0]
    assert [cell.paragraphs[0].runs[0].bold for cell in head.cells] == [None, None]


@pytest.mark.parametrize(
    ("is_apart", "places"),
    [
        *((False, (1, 3, 5)), (False, (2, 4, 5))),
        # An empty paragraph ends the section, so the next one begins behind it.
        *((True, (2, 3, 6)), (True, (1, 5, 7))),
    ],
)
def test_a_table_is_as_wide_as_its_page_allows(
    word: Word, is_apart: bool, places: tuple[int, ...]
) -> None:
    table = "| a | b |\n|---|---|\n| 1 | 2 |"
    changes = [{"after": place, "add": table} for place in places]
    done = word.change(sections(is_apart=is_apart), *changes)
    assert done.code == 0, done.err
    first, across, last = (
        sum(column.width or 0 for column in one.columns) for one in word.made().tables
    )
    assert first == last and across > first * 1.3


def test_columns_of_a_page_make_a_table_narrow(word: Word) -> None:
    document = Document()
    document.add_paragraph("Text")
    table = {"after": 1, "add": "| a | b |\n|---|---|\n| 1 | 2 |"}
    widths = []
    for columns in ("", '<w:cols w:num="2" w:space="700"/>', None):
        section = document.element.body.sectPr
        if columns is None:
            document.element.body.remove(section)
        elif columns:
            section.remove(section.find(qn("w:cols")))
            section.append(xml(columns))
        done = word.change(document, table)
        assert done.code == 0, done.err
        widths.append(sum(one.width or 0 for one in word.made().tables[0].columns))
    assert widths[1] < widths[0] / 2
    assert widths[2] == pytest.approx(Cm(16), abs=2000)


def test_a_table_can_have_a_share_of_the_page_as_its_width(word: Word) -> None:
    document = Document()
    table = document.add_table(rows=2, cols=2, style="Light Grid Accent 1")
    for cell in table._cells:
        cell.text = "x"
    width = table._tbl.tblPr.find(qn("w:tblW"))
    width.set(qn("w:w"), "5000")
    width.set(qn("w:type"), "pct")
    done = word.change(document, {"after": 1, "add": "| a | b |\n|---|---|\n| 1 | 2 |"})
    assert done.code == 0, done.err
    new = word.made().tables[1]
    assert new.style is not None and new.style.name == "Light Grid Accent 1"
    size = new._tbl.tblPr.find(qn("w:tblW"))
    assert (size.get(qn("w:w")), size.get(qn("w:type"))) == ("5000", "pct")
