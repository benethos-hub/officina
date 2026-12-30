"""The table of contents of a Word document goes along with its headings."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Twips

from word_pieces import (
    PLAN,
    Form,
    Line,
    Word,
    add,
    as_stored,
    contents,
    field,
    item,
    note,
    notes,
    number_headings,
    plan,
    run,
    xml,
)

LINKED = Form()
FORMS = (
    LINKED,
    Form(is_boxed=True),
    Form(is_link=False, takes=' TOC \\o "1-3" \\z \\u '),
    Form(ends_inside=True),
)
GOAL, SCOPE, BARRIER, COSTS = PLAN
PAGES = "Word counts them when a person marks the whole text and presses F9."
TEXT = "\n\nThree of them matter."


def _new(level: int, words: str, page: int, number: int = 1) -> Line:
    """Return the entry that a new heading gets."""
    return Line(level, words, page, f"_Toc{249536153 + number}")


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize(
    ("changes", "lines", "said"),
    [
        # A chapter that is new.
        (
            [{"after": "A plan", "add": f"# Risks{TEXT}\n\n## Rain"}],
            (_new(1, "Risks", 1), _new(2, "Rain", 1, 2), *PLAN),
            'added "Risks" in front of "Goal", added "Rain" behind "Risks"',
        ),
        (
            [{"after": "Goal", "chapter": True, "add": f"# Risks{TEXT}"}],
            (GOAL, _new(1, "Risks", 1), SCOPE, BARRIER, COSTS),
            'added "Risks" behind "Goal"',
        ),
        (
            [{"after": "Costs", "chapter": True, "add": f"# Risks{TEXT}"}],
            (*PLAN, _new(1, "Risks", 4)),
            'added "Risks" behind "Costs"',
        ),
        (
            [{"after": "Goal", "chapter": True, "add": f"## Risks{TEXT}"}],
            (GOAL, _new(2, "Risks", 1), SCOPE, BARRIER, COSTS),
            'added "Risks" behind "Goal"',
        ),
        # One that goes.
        ([{"remove": "Goal", "chapter": True}], PLAN[1:], 'removed "Goal"'),
        (
            [{"remove": "Barrier", "chapter": True}],
            (GOAL, SCOPE, COSTS),
            'removed "Barrier"',
        ),
        ([{"remove": "Costs", "chapter": True}], PLAN[:-1], 'removed "Costs"'),
        # Another text.
        (
            [{"block": "Scope", "text": "Scope and aim"}],
            (GOAL, replace(SCOPE, words="Scope and aim"), BARRIER, COSTS),
            '"Scope" is "Scope and aim" now',
        ),
        # Several at once.
        (
            [
                {"remove": "Goal", "chapter": True},
                {"after": "Goal", "chapter": True, "add": "# Aim\n\n### Deep"},
                {"block": "Costs", "text": "Prices"},
            ],
            (
                _new(1, "Aim", 2),
                _new(3, "Deep", 2, 2),
                SCOPE,
                BARRIER,
                replace(COSTS, words="Prices"),
            ),
            '"Costs" is "Prices" now, added "Aim" in front of "Scope", added "Deep"'
            ' behind "Aim", removed "Goal"',
        ),
    ],
)
def test_the_entries_go_along_with_the_headings(
    word: Word,
    form: Form,
    changes: list[Any],
    lines: tuple[Line, ...],
    said: str,
) -> None:
    document = plan(form)
    if changes[0].get("after") == "A plan":
        # The place in front of all chapters is the one behind the table.
        changes = [{**changes[0], "after": len(contents(document)) + 1}]
    done = word.change(document, *changes)
    assert done.code == 0, done.err
    assert contents(word.made()) == as_stored(*form.lines(*lines))
    sentence = f"The table of contents: {said}. The pages in it are those from before."
    assert f"{sentence} {PAGES}" in done.out
    # Every entry points to a heading that says the same.
    for line in lines:
        assert _heading_of(word, line.name) == line.words


def _heading_of(word: Word, name: str) -> str:
    """Return the text between the marks of a place."""
    found = [
        one
        for one in word.made().element.body.iter(qn("w:bookmarkStart"))
        if one.get(qn("w:name")) == name
    ]
    assert len(found) == 1
    begin = found[0]
    heading = begin.getparent()
    assert begin.getprevious().tag == qn("w:pPr")
    assert heading[-1].tag == qn("w:bookmarkEnd")
    assert heading[-1].get(qn("w:id")) == begin.get(qn("w:id"))
    return str(heading.text)


@pytest.mark.parametrize("form", FORMS)
def test_a_table_stays_as_it_is_when_no_heading_changes(word: Word, form: Form) -> None:
    done = word.change(plan(form), {"replace": "On goal", "with": "On the goal"})
    assert contents(word.made()) == as_stored(*form.lines(*PLAN))
    said = f"The pages in the table of contents are those from before. {PAGES}"
    assert said in done.out
    assert "added" not in done.out


def test_words_change_everywhere_in_the_headings_and_in_the_table(word: Word) -> None:
    change = {"replace": "goal", "with": "aim", "everywhere": True}
    document = plan(LINKED)
    document.add_heading("The goal again", 1)
    done = word.change(document, change)
    assert done.code == 0, done.err
    # That heading had no entry. The one that has another text does not get one.
    assert contents(word.made()) == as_stored(*LINKED.lines(*PLAN))
    assert '"The aim again" had no entry and gets none' in done.out
    done = word.change(plan(LINKED), {**change, "replace": "Goal", "with": "Aim"})
    changed = LINKED.lines(replace(GOAL, words="Aim"), *PLAN[1:])
    assert contents(word.made()) == as_stored(*changed)
    # The entry goes along, so nobody has to know that it was left alone at first.
    assert "Left alone" not in done.out


def test_an_entry_that_was_out_of_date_stays_so(word: Word) -> None:
    old = (GOAL, replace(SCOPE, words="Reach"), BARRIER, replace(COSTS, name="_Toc7"))
    done = word.change(plan(LINKED, old), {"block": "Barrier", "text": "Gate"})
    assert done.code == 0, done.err
    lines = (*old[:2], replace(BARRIER, words="Gate"), old[3])
    assert contents(word.made()) == as_stored(*LINKED.lines(*lines))
    # When its own heading gets another text, it gets that too.
    word.change(plan(LINKED, old), {"block": "Scope", "text": "Aim"})
    lines = (GOAL, replace(SCOPE, words="Aim"), BARRIER, old[3])
    assert contents(word.made()) == as_stored(*LINKED.lines(*lines))


def test_the_name_of_a_place_is_new_in_the_whole_document(word: Word) -> None:
    document = plan(LINKED)
    header = document.sections[0].header.paragraphs[0]._p
    header.append(xml('<w:bookmarkStart w:id="70" w:name="_Toc500000000"/>'))
    header.append(xml('<w:bookmarkEnd w:id="70"/>'))
    notes(document, "footnote", {2: "A note."})
    add(document, run("With one"), note("footnote", 2))
    word.change(document, {"after": "Goal", "add": "# One\n\n# Two"})
    marks = list(word.made().element.body.iter(qn("w:bookmarkStart")))
    new = [(one.get(qn("w:id")), one.get(qn("w:name"))) for one in marks][1:3]
    assert new == [("71", "_Toc500000001"), ("72", "_Toc500000002")]


def test_what_an_entry_leaves_out_of_its_heading(word: Word) -> None:
    document = plan(LINKED)
    notes(document, "footnote", {2: "A note."})
    parts = (
        *(run(" Two"), "<w:r><w:br/></w:r>", run("lines", "<w:i/>")),
        *(note("footnote", 2), run("hidden", "<w:vanish/>")),
        *(run(" shown", '<w:vanish w:val="0"/>'), '<w:r><w:br w:type="page"/></w:r>'),
    )
    add(document, *parts, style="Heading 1")
    document.add_paragraph("Behind")
    done = word.change(document, {"replace": "shown", "with": "seen"})
    assert '"Two lines seen" had no entry and gets none' in done.out


@pytest.mark.parametrize(
    ("form", "lines", "levels", "why"),
    [
        (replace(LINKED, takes=' TOC \\o "1-3" \\n \\h '), PLAN, 3, "says \\n"),
        (replace(LINKED, takes=' TOC \\o "1-3" \\b Part '), PLAN, 3, "says \\b"),
        (replace(LINKED, takes=' TOC \\o "1-3" \\f '), PLAN, 3, "out of the text"),
        (LINKED, PLAN[:2], 1, "no entry of level 2, and the document has no style"),
        (LINKED, (replace(GOAL, name="_Toc7"),), 3, "could be the model for a new one"),
    ],
)
def test_a_table_is_left_alone_when_the_program_is_not_sure(
    word: Word, form: Form, lines: tuple[Line, ...], levels: int, why: str
) -> None:
    document = plan(form, lines, levels)
    done = word.change(document, {"after": "Goal", "add": "## Risks"})
    assert done.code == 0, done.err
    assert contents(word.made()) == as_stored(*form.lines(*lines))
    said = "The table of contents stays as it was, although a heading changed: "
    assert said in done.out
    assert why in done.out.partition(said)[2].partition(". Word brings")[0]
    assert b"_Toc249536154" not in word.file()["word/document.xml"]


def _with_a_change(document: Any) -> None:
    line = document.paragraphs[2]._p
    line.append(xml(f'<w:ins w:id="90" w:author="A">{run("new")}</w:ins>'))


def _with_a_section(document: Any) -> None:
    document.paragraphs[2]._p.pPr.append(xml("<w:sectPr/>"))


def _with_a_table(document: Any) -> None:
    document.paragraphs[2]._p.addnext(document.add_table(1, 1)._tbl)


def _without_a_place(document: Any) -> None:
    line = document.paragraphs[2]._p
    line.addnext(xml(f"<w:p>{run('A line')}</w:p>"))


def _in_a_cell(document: Any) -> None:
    cell = document.add_table(1, 1).cell(0, 0)._tc
    for one in [one._p for one in document.paragraphs[1:6]]:
        cell.append(one)
    document.add_paragraph()


def _with_a_symbol(document: Any) -> None:
    sign = '<w:r><w:sym w:font="Wingdings" w:char="F0E0"/></w:r>'
    heading = next(one for one in document.paragraphs if one.text == "Goal")
    heading._p.append(xml(sign))


@pytest.mark.parametrize(
    ("harm", "why"),
    [
        (_with_a_change, "changes that nobody has accepted yet"),
        (_with_a_section, "a section of pages ends in it"),
        (_with_a_table, "something else than lines stands in it"),
        (_without_a_place, "does not say which heading and which page it means"),
        (_in_a_cell, "it stands in a cell of a table"),
        (_with_a_symbol, "holds something that is no text"),
    ],
)
def test_a_table_is_left_alone_in_a_form_that_is_not_known(
    word: Word, harm: Any, why: str
) -> None:
    document = plan(LINKED)
    harm(document)
    before = contents(document)
    named = "Goal[symbol]" if harm is _with_a_symbol else "Goal"
    done = word.change(
        document,
        {"replace": "Goal", "with": "Aim", "in": named},
        {"after": "Costs", "chapter": True, "add": "# Risks"},
    )
    assert done.code == 0, done.err
    assert contents(word.made()) == before
    assert why in done.out.partition("although a heading changed: ")[2]


def test_a_table_does_not_lose_its_last_entry(word: Word) -> None:
    done = word.change(plan(LINKED, PLAN[:1]), {"remove": "Goal", "chapter": True})
    assert contents(word.made()) == as_stored(*LINKED.lines(GOAL))
    assert "no entry would be left in it" in done.out


def test_a_table_that_goes_itself_is_not_spoken_of(word: Word) -> None:
    done = word.change(plan(LINKED), {"remove": [2, 6]}, {"remove": "Goal"})
    assert done.code == 0, done.err
    assert "table of contents" not in done.out


def test_two_tables_share_the_place_of_a_new_heading(word: Word) -> None:
    document = plan(LINKED)
    high = replace(LINKED, takes=' TOC \\o "1-1" ')
    top = (GOAL, SCOPE, COSTS)
    for one in high.lines(*top):
        document.element.body.insert(len(document.element.body) - 1, xml(one))
    done = word.change(document, {"after": "Costs", "add": "# Risks\n\n## Rain"})
    assert "The table of contents in block 2: added" in done.out
    assert 'in block 15: added "Risks" behind "Costs". The pages' in done.out
    risks = _new(1, "Risks", 4)
    lines = LINKED.lines(*PLAN, risks, _new(2, "Rain", 4, 2))
    assert contents(word.made()) == as_stored(*lines, *high.lines(*top, risks))
    marks = word.file()["word/document.xml"].count(b"<w:bookmarkStart")
    assert marks == len(PLAN) + 2


def test_a_range_that_begins_in_an_entry_stays_whole(word: Word) -> None:
    document = plan(LINKED)
    first, last = (document.paragraphs[at]._p for at in (1, 4))
    first.insert(1, xml('<w:bookmarkStart w:id="80" w:name="all"/>'))
    last.append(xml('<w:bookmarkEnd w:id="80"/>'))
    for name in ("Goal", "Costs"):
        done = word.change(document, {"remove": name, "chapter": True})
        assert done.code == 0, done.err
        text = word.file()["word/document.xml"]
        assert len(re.findall(rb'<w:bookmark\w+ w:id="80"', text)) == 2


def test_the_field_of_a_table_can_say_which_styles_it_takes(word: Word) -> None:
    form = replace(LINKED, takes=' TOC \\o "2-2" \\h \\z \\t "Side heading;1" ')
    document = plan(form, (BARRIER,))
    style = document.styles.add_style("Side heading", 1)
    style.element.set(qn("w:styleId"), "Sideheading")
    document.add_paragraph("In between", style="Side heading")
    done = word.change(document, {"block": "In between", "text": "Steps"})
    assert '"Steps" had no entry and gets none' in done.out
    changes = ({"after": "Goal", "add": "Text"}, {"after": "Goal", "add": "# Risks"})
    done = word.change(document, *changes)
    assert "added" not in done.out.partition("table of contents")[0].partition("3.")[2]
    assert contents(word.made()) == as_stored(*form.lines(BARRIER))


def test_a_list_of_captions_is_no_table_of_contents(word: Word) -> None:
    document = Document()
    add(document, *field(' TOC \\h \\z \\c "Figure" ', run("Figure 1"), run("\t1")))
    document.add_heading("Goal", 1)
    done = word.change(document, {"block": "Goal", "text": "Aim"})
    said = "The document has a list of captions. The program does not bring that up to"
    assert said in done.out
    assert "table of contents" not in done.out


def test_the_list_of_the_blocks_says_what_happens_to_the_table(word: Word) -> None:
    plan(LINKED).save(str(word.folder / "new.docx"))
    *_, about = word.blocks()
    assert about == (
        "The document has a table of contents. The program brings its entries along"
        " when you change, add or remove a heading. Set none by hand. The pages in it"
        f" stay, and {PAGES}"
    )
    unknown = replace(LINKED, takes=' TOC \\o "1-3" \\n ')
    plan(unknown).save(str(word.folder / "new.docx"))
    said = "The program leaves it alone, because its field says \\n. Word brings it up"
    assert said in word.blocks()[-1]


def test_the_last_line_of_the_list_says_how_to_go_on(word: Word) -> None:
    plan(LINKED).save(str(word.folder / "a plan.docx"))
    for more in ((), ("--blocks", "1-2")):
        last = word.run("a plan.docx", *more).out.splitlines()[-1]
        assert last.endswith("a plan.docx' ../temp/changes.json ../temp/new.docx")


# The plan with numbers that Word counts.
COUNTED = tuple(
    replace(line, number=number)
    for line, number in zip(PLAN, ("1.", "2.", "1.", "3."), strict=True)
)


def _counted_plan(
    form: Form = LINKED, lines: tuple[Line, ...] = COUNTED, *signs: str
) -> Any:
    document = plan(form, lines)
    number_headings(document, *(signs or ("decimal", "decimal")))
    return document


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize(
    ("changes", "lines", "said"),
    [
        (
            [{"after": "Goal", "chapter": True, "add": "# Risks\n\n## Rain"}],
            (
                COUNTED[0],
                replace(_new(1, "Risks", 1), number="2."),
                replace(_new(2, "Rain", 1, 2), number="1."),
                replace(COUNTED[1], number="3."),
                COUNTED[2],
                replace(COUNTED[3], number="4."),
            ),
            'added "Risks" behind "Goal", added "Rain" behind "Risks", 2 numbers moved',
        ),
        (
            [{"remove": "Scope", "chapter": True}, {"block": "Costs", "text": "Fees"}],
            (COUNTED[0], replace(COUNTED[3], words="Fees", number="2.")),
            '"Costs" is "Fees" now, removed "Scope", removed "Barrier", one number'
            " moved",
        ),
        (
            [{"remove": "Costs", "chapter": True}],
            COUNTED[:-1],
            'removed "Costs"',
        ),
        (
            [{"block": "Scope", "text": "Aim"}],
            (COUNTED[0], replace(COUNTED[1], words="Aim"), *COUNTED[2:]),
            '"Scope" is "Aim" now',
        ),
    ],
)
def test_the_numbers_of_the_headings_go_along(
    word: Word, form: Form, changes: list[Any], lines: tuple[Line, ...], said: str
) -> None:
    done = word.change(_counted_plan(form), *changes)
    assert done.code == 0, done.err
    assert contents(word.made()) == as_stored(*form.lines(*lines))
    assert f"The table of contents: {said}. The pages" in done.out


def test_a_numbered_line_of_the_text_moves_the_numbers_too(word: Word) -> None:
    document = plan(LINKED)
    number_headings(document, "decimal", "decimal")
    number = str(document.styles["Heading 1"].element.pPr.numPr.numId.val)
    item(document, number, 0, "A line")
    line = document.paragraphs[-1]._p
    next(one for one in document.paragraphs if one.text == "Goal")._p.addnext(line)
    numbers = ("1.", "3.", "1.", "4.")
    before = [replace(a, number=b) for a, b in zip(PLAN, numbers, strict=True)]
    body = document.element.body
    for old, new in zip(document.paragraphs[1:5], LINKED.lines(*before), strict=False):
        body.replace(old._p, xml(new))
    done = word.change(document, {"remove": "A line"})
    assert done.code == 0, done.err
    assert contents(word.made()) == as_stored(*LINKED.lines(*COUNTED))
    assert "The table of contents: 2 numbers moved. The pages" in done.out


@pytest.mark.parametrize(
    ("sign", "many", "numbers"),
    [
        ("lowerLetter", 28, {1: "a.", 26: "z.", 27: "aa.", 28: "bb."}),
        ("upperLetter", 2, {1: "A.", 2: "B."}),
        ("lowerRoman", 9, {1: "i.", 4: "iv.", 9: "ix."}),
        ("upperRoman", 49, {40: "XL.", 49: "XLIX."}),
        ("decimalZero", 10, {1: "01.", 9: "09.", 10: "10."}),
    ],
)
def test_the_forms_of_the_numbers(
    word: Word, sign: str, many: int, numbers: dict[int, str]
) -> None:
    document = _counted_plan(LINKED, COUNTED[:1], sign, "decimal")
    for one in document.paragraphs[4:]:
        one._p.getparent().remove(one._p)
    for number in range(2, many + 1):
        document.add_heading(f"Chapter {number}", 1)
    known = xml(LINKED.lines(replace(GOAL, number=numbers.get(1, "I.")))[0])
    document.element.body.replace(document.paragraphs[1]._p, known)
    done = word.change(document, {"after": len(document.paragraphs), "add": "# Last"})
    assert 'added "Last" behind "Goal"' in done.out
    # The last heading has the number behind that of the one in front of it.
    done = word.change(None, {"remove": f"Chapter {many}"})
    assert "one number moved" in done.out
    last = re.findall(r">([^<>]+)</w:t>", contents(word.made())[1])[0]
    assert last == numbers[many]


@pytest.mark.parametrize("number", ["7.", ""])
def test_numbers_that_a_plain_count_does_not_give_are_left_alone(
    word: Word, number: str
) -> None:
    lines = (*COUNTED[:3], replace(COUNTED[3], number=number))
    document = _counted_plan(LINKED, lines)
    done = word.change(document, {"remove": "Goal", "chapter": True})
    assert contents(word.made()) == as_stored(*LINKED.lines(*lines))
    why = "a plain count does not give the numbers in it"
    assert f"although a heading changed: {why}. Word" in done.out
    # Another text alone moves no number.
    done = word.change(document, {"block": "Goal", "text": "Aim"})
    assert '"Goal" is "Aim" now' in done.out


def test_a_form_that_nobody_counts_is_left_alone(word: Word) -> None:
    lines = tuple(replace(one, number="First") for one in COUNTED)
    document = _counted_plan(LINKED, lines, "ordinalText", "decimal")
    done = word.change(document, {"remove": "Goal", "chapter": True})
    assert contents(word.made()) == as_stored(*LINKED.lines(*lines))
    assert "Word numbers them in a way that the program does not count" in done.out


def test_the_rules_of_a_list_can_say_how_it_goes_on(word: Word) -> None:
    """A number can be passed over, begin anew, and never begin anew."""
    document = plan(LINKED, (replace(GOAL, number="1."),))
    number_headings(document, "decimal", "decimal", "decimal")
    rules = document.part.numbering_part.element
    levels = list(rules[0].iterchildren(qn("w:lvl")))
    levels[2].find(qn("w:lvlText")).set(qn("w:val"), "%1.%2.%3")
    levels[2].insert(1, xml('<w:suff w:val="space"/>'))
    done = word.change(
        document, {"after": "Costs", "chapter": True, "add": "### Deep\n\n# Next"}
    )
    # Its number has a blank behind it, and no entry in the table looks like that.
    assert "no entry in it could be the model for a new one" in done.out
    levels[2].remove(levels[2].find(qn("w:suff")))
    change = {"after": "Costs", "chapter": True, "add": "### Deep\n\n## Low"}
    word.change(document, change)
    assert _numbers(word) == ["1.", "3.1.1", "2."]
    # A level that never begins anew and that was passed over has no number to show.
    levels[1].insert(1, xml('<w:lvlRestart w:val="0"/>'))
    word.change(document, change)
    assert _numbers(word) == ["1.", "3.1.1", "2."]
    word.change(document, {"after": "Goal", "add": "### Deep"})
    assert _numbers(word) == ["1."]


def _numbers(word: Word) -> list[str]:
    """Return what stands first in each entry."""
    *entries, _ = contents(word.made())
    return [re.findall(r">([^<>]+)</w:t>", one)[0] for one in entries]


def test_a_new_level_moves_the_place_behind_the_number(word: Word) -> None:
    document = _counted_plan(LINKED, COUNTED[:2])
    document.styles["toc 2"].paragraph_format.left_indent = Twips(240)
    for one in document.paragraphs[1:3]:
        one._p.pPr.append(xml('<w:tabs><w:tab w:val="left" w:pos="480"/></w:tabs>'))
    word.change(document, {"after": "Goal", "add": "## Risks"})
    stops = [one.paragraph_format.tab_stops for one in word.made().paragraphs[1:4]]
    assert [Twips(480), Twips(960), Twips(480)] == [one[0].position for one in stops]
