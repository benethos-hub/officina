"""The programs of the skill word-document do what its instructions promise.

They run in the image for commands, which has the library that they need. The tests of
all that can change in a document are in the files ``test_change_document*.py``.
"""

from __future__ import annotations

import json
import subprocess
import zipfile
import zlib
from pathlib import Path
from typing import Any

import pytest

SKILL = Path(__file__).resolve().parent.parent / "config" / "skills" / "word-document"
# Reads a document with the library and prints what the tests look at.
READ = """
import json, sys
from docx import Document
from docx.oxml.ns import qn

document = Document(sys.argv[1])
section = document.sections[0]
print(json.dumps({
    "blocks": [[one.style.name, one.text] for one in document.paragraphs],
    "runs": [
        [run.text, bool(run.bold), bool(run.italic), run.style.name]
        for one in document.paragraphs for run in one.runs
    ],
    "links": [
        [link.text, link.address] for one in document.paragraphs
        for link in one.hyperlinks
    ],
    "lists": [
        [one.text, one._p.pPr.numPr.ilvl.val, one._p.pPr.numPr.numId.val]
        for one in document.paragraphs
        if one._p.pPr is not None and one._p.pPr.numPr is not None
    ],
    "tables": [
        [[cell.text for cell in row.cells] for row in table.rows]
        for table in document.tables
    ],
    "heads": [
        [row._tr.trPr.find(qn("w:tblHeader")) is not None for row in table.rows]
        for table in document.tables
    ],
    "pictures": [round(one.width.cm, 1) for one in document.inline_shapes],
    "page": [round(one.cm, 1) for one in (
        section.page_width, section.page_height, section.left_margin,
        section.top_margin,
    )],
    "title": document.core_properties.title,
}))
"""


class Program:
    """Runs the programs in a folder, without a network."""

    def __init__(self, image: str, folder: Path) -> None:
        self._image, self.folder = image, folder
        # The user of the image is another one than that of the folder.
        folder.chmod(0o777)

    def make(self, text: str | None, *options: str, target: str = "a.docx") -> Any:
        if text is not None:
            (self.folder / "a.md").write_text(text, encoding="utf-8")
        program = "/skill/scripts/make_document.py"
        return self._run("python", "-B", program, "a.md", target, *options)

    def change(self, *arguments: str) -> Any:
        program = "/skill/scripts/change_document.py"
        return self._run("python", "-B", program, *arguments)

    def read(self) -> Any:
        done = self._run("python", "-c", READ, "a.docx")
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    def _run(self, *command: str) -> subprocess.CompletedProcess[str]:
        options = ("--rm", "--pull", "never", "--network", "none", "--workdir", "/work")
        skill = f"type=bind,source={SKILL},target=/skill,readonly"
        work = f"type=bind,source={self.folder},target=/work"
        return subprocess.run(
            ["docker", "run", *options, "--mount", skill, "--mount", work]
            + ["--read-only", "--cap-drop", "ALL", self._image, *command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )


@pytest.fixture
def program(image_for_commands: str, tmp_path: Path) -> Program:
    return Program(image_for_commands, tmp_path)


def _picture(width: int, height: int) -> bytes:
    def part(kind: bytes, content: bytes) -> bytes:
        check = zlib.crc32(kind + content).to_bytes(4, "big")
        return len(content).to_bytes(4, "big") + kind + content + check

    size = width.to_bytes(4, "big") + height.to_bytes(4, "big")
    lines = zlib.compress((b"\0" + bytes(3 * width)) * height)
    return b"".join(
        (
            b"\x89PNG\r\n\x1a\n",
            part(b"IHDR", size + bytes((8, 2, 0, 0, 0))),
            part(b"IDAT", lines),
            part(b"IEND", b""),
        )
    )


def test_a_text_becomes_a_document_with_an_outline(program: Program) -> None:
    text = (
        "# Fees & <more>\n\nIt is **bold**, *italic*, ***both*** and `x * y`.\n"
        "The name snake_case and 2 * 3 stay.\n\n"
        "## A table\n\n| Day | Euro |\n|---|---:|\n| 1 | **3** |\n| 2 \\| 3 | 4 |\n\n"
        "> Said\n> so.\n\n```sh\nls  -l\n# no heading\n```\n---\n"
        "See [the **rules**](https://rules.example/a?b=1&c=2).\n"
    )
    done = program.make(text, "--title", "Fees & <November>", "--language", "de")
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "Made a.docx",
        "Headings: 2",
        "  1 Fees & <more>",
        "    2 A table",
        "Tables: 1",
        "  2 rows below the head, 2 columns: Day | Euro",
        "Pictures: 0",
        "Left as text, line 1: <more>",
    ]
    found = program.read()
    assert found["title"] == "Fees & <November>"
    assert found["page"] == [21.0, 29.7, 2.5, 2.5]
    blocks = [one for one in found["blocks"] if one[1].strip()]
    assert blocks == [
        ["Title", "Fees & <November>"],
        ["Heading 1", "Fees & <more>"],
        [
            "Normal",
            "It is bold, italic, both and x * y. The name snake_case and 2 * 3 stay.",
        ],
        ["Heading 2", "A table"],
        ["Quote", "Said so."],
        ["Code Block", "ls  -l\n# no heading"],
        ["Normal", "See the rules."],
    ]
    for run in (
        ["bold", True, False, "Default Paragraph Font"],
        ["italic", False, True, "Default Paragraph Font"],
        ["both", True, True, "Default Paragraph Font"],
        ["x * y", False, False, "Code Text"],
    ):
        assert run in found["runs"]
    assert found["links"] == [["the rules", "https://rules.example/a?b=1&c=2"]]
    assert found["tables"] == [[["Day", "Euro"], ["1", "3"], ["2 | 3", "4"]]]
    assert found["heads"] == [[True, False, False]]
    with zipfile.ZipFile(program.folder / "a.docx") as opened:
        styles = opened.read("word/styles.xml")
        assert b'w:lang w:val="de-DE"' in styles
        # A strict reader wants the shade in front of the spacing.
        block = styles.partition(b'w:styleId="CodeBlock"')[2].partition(b"</w:style>")[
            0
        ]
        assert 0 < block.index(b"<w:shd") < block.index(b"<w:spacing")
        foots = [one for one in opened.namelist() if one.startswith("word/footer")]
        assert any(b'w:instr="PAGE"' in opened.read(one) for one in foots)
        assert b'w:br w:type="page"' in opened.read("word/document.xml")


def test_each_numbered_list_counts_for_itself(program: Program) -> None:
    text = (
        "1. a\n   - b\n   - c\n     goes on\n2. d\n\n   more of d\n3. e\n\nBetween.\n\n"
        "5. f\n\n- g\n  1. h\n     - i\n       - j\n"
    )
    done = program.make(text)
    assert "Left as text, line 17: a list of level 4, now at level 3" in done.stdout
    found = program.read()
    levels = [[text, level] for text, level, _ in found["lists"]]
    assert levels == [
        *(["a", 0], ["b", 1], ["c goes on", 1], ["d", 0], ["e", 0], ["f", 0]),
        *(["g", 0], ["h", 1], ["i", 2], ["j", 2]),
    ]
    number = {text: number for text, _, number in found["lists"]}
    assert number["a"] == number["d"] == number["e"]
    assert len({number["a"], number["f"], number["h"], number["b"]}) == 4
    with zipfile.ZipFile(program.folder / "a.docx") as opened:
        assert b'w:startOverride w:val="5"' in opened.read("word/numbering.xml")


def test_a_picture_is_as_wide_as_the_text(program: Program) -> None:
    (program.folder / "wide one.png").write_bytes(_picture(40, 20))
    (program.folder / "tall.png").write_bytes(_picture(10, 100))
    text = "![A & b](wide%20one.png)\n\n![](tall.png)\n"
    done = program.make(text)
    assert done.returncode == 0, done.stderr
    assert "Pictures: 2\n  wide%20one.png: A & b\n  tall.png\n" in done.stdout
    found = program.read()
    # One that is too tall for the page is smaller.
    assert found["pictures"] == [16.0, 2.1]
    assert ["Caption", "A & b"] in found["blocks"]


def test_what_is_not_understood_is_named(program: Program) -> None:
    text = (
        "##### Deep\n\nA<br>b[^1] and **open.\n\n| a | b |\n| 1 | 2 |\n\n"
        "See ![x](y.png) and [z](z.md).\n\n| a | b |\n|---|---|\n| 1 | 2 | 3 |\n\n"
        "```\nx"
    )
    done = program.make(text)
    assert done.returncode == 0, done.stderr
    left = [one for one in done.stdout.splitlines() if one.startswith("Left as text")]
    assert [one.removeprefix("Left as text, ") for one in left] == [
        "line 1: a heading of level 5",
        "line 3: <br>",
        "line 3: [^1]",
        "line 3: ** without its other half",
        "line 5: a table without a line of dashes that fits below its head",
        "line 8: a picture inside of a text",
        "line 8: the link to z.md, which is no address of the web",
        "line 12: the cells of a row that its table has no column for",
        "line 14: a block of code without an end",
    ]
    texts = [text for _, text in program.read()["blocks"]]
    assert "A<br>b[^1] and **open." in texts


def test_what_a_reader_would_see_by_mistake_is_named(program: Program) -> None:
    text = (
        "A <!-- **not** done --> b.\n\n<!-- Two\n\nparts -->\n\nIt is ~~old~~ new.\n\n"
        "See [the rules][one] and [two][], not a[0][1] or `x[0] [1][2]`.\n\n"
        '[one]: https://rules.example/a\n[two]: <https://two.example> "Two"\n\n'
        "[Note]: this is a sentence.\n"
    )
    done = program.make(text)
    assert done.returncode == 0, done.stderr
    left = [one for one in done.stdout.splitlines() if one.startswith("Left as text")]
    assert [one.removeprefix("Left as text, ") for one in left] == [
        "line 1: a comment, which the reader sees",
        "line 3: a comment, which the reader sees",
        "line 7: ~~old~~",
        "line 9: the link [the rules][one], which does not hold its address",
        "line 9: the link [two][], which does not hold its address",
        "line 11: the address [one]: https://rules.example/a, which no link uses",
        'line 11: the address [two]: <https://two.example> "Two", which no link uses',
    ]
    assert ["Normal", "A <!-- **not** done --> b."] in program.read()["blocks"]


@pytest.mark.parametrize(
    ("text", "options", "target", "reason"),
    [
        (None, (), "a.docx", "There is no file a.md."),
        ("a", (), "a.pdf", "does not end in .docx"),
        ("a", (), "none/a.docx", "cannot be written"),
        ("a", ("--language", "a b"), "a.docx", "is no language"),
        ("\n![a](b.png)", (), "a.docx", "There is no picture b.png, line 2."),
        ("![a](a.md)", (), "a.docx", "cannot be read"),
        ("![a](https://a.example/b.png)", (), "a.docx", "Nothing is fetched"),
        ("![a](//a.example/b.png)", (), "a.docx", "Nothing is fetched"),
    ],
)
def test_the_program_says_why_it_makes_nothing(
    text: str | None,
    options: tuple[str, ...],
    target: str,
    reason: str,
    program: Program,
) -> None:
    done = program.make(text, *options, target=target)
    assert (done.returncode, done.stdout) == (1, "")
    assert reason in done.stderr
    assert "Traceback" not in done.stderr
    assert not (program.folder / "a.docx").exists()


def test_a_character_that_a_file_cannot_hold_is_replaced(program: Program) -> None:
    assert program.make("a\x00b\x0bc").returncode == 0
    assert ["Normal", "a\ufffdb\ufffdc"] in program.read()["blocks"]


def test_a_document_that_was_made_can_be_changed(program: Program) -> None:
    text = (
        "# Costs\n\nThe fee is **100 EUR**.\n\n| Day | Euro |\n|---|---|\n| 1 | 3 |\n"
    )
    assert program.make(text, target="old.docx").returncode == 0
    listed = program.change("old.docx")
    *lines, last = listed.stdout.splitlines()
    assert last.startswith("To change it, ")
    assert lines == [
        "old.docx has 4 blocks. Their texts are shown whole.",
        "1 heading 1: Costs",
        "2 text: The fee is 100 EUR.",
        "3 table, 2 rows, 2 columns:",
        "    row 1: Day | Euro",
        "    row 2: 1 | 3",
        "4 empty",
        "footer 1: 1",
    ]
    changes = [
        {"replace": "100 EUR", "with": "120 EUR"},
        {"table": 3, "after": 2, "add": [["2", "4"]]},
        {"after": "Costs", "chapter": True, "add": "## Risks\n\n- None\n- `x`"},
    ]
    (program.folder / "changes.json").write_text(json.dumps(changes))
    done = program.change("old.docx", "changes.json", "a.docx")
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines()[0] == "Made a.docx"
    found = program.read()
    assert found["tables"] == [[["Day", "Euro"], ["1", "3"], ["2", "4"]]]
    assert ["Heading 2", "Risks"] in found["blocks"]
    assert ["120 EUR", True, False, "Default Paragraph Font"] in found["runs"]
    assert [one[:2] for one in found["lists"]] == [["None", 0], ["x", 0]]
    (program.folder / "changes.json").write_text('[{"remove": 9}]')
    done = program.change("old.docx", "changes.json", "b.docx")
    assert (done.returncode, done.stdout) == (1, "")
    assert "There is no block 9. The last one is 4." in done.stderr
    assert not (program.folder / "b.docx").exists()
