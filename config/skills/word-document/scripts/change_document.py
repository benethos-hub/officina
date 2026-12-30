"""Show the blocks of a Word document, or change them as a file in JSON says.

The changes are made all together or not at all. The document stays as it is, and the
result is a new file. What no change names is the same there as before.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from collections.abc import Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any, Final

from docx.oxml.ns import qn
from lxml import etree
from word.block_order import RANGE_MARKS
from word.contents import Contents
from word.listing import shown
from word.looks import LOOK
from word.opened import SECTION, OpenedDocument
from word.plan import Plan, UnknownChangeError
from word.reader import PARAGRAPH, blocks_in
from word.texts import CannotChangeError, Element

_RELATION: Final = qn("r:id").removesuffix("id")
# Notes and boxes are counted anew when one of them goes.
_COUNTED: Final = re.compile(r"(?<=[a-z]) \d+(?=\])")


def change(source: Path, changes: Path, target: Path) -> str:
    """Make the changes and write the new document. Return what was done."""
    if target.suffix.lower() != ".docx":
        raise CannotChangeError(
            f"The name of the new document does not end in .docx: {target}"
        )
    if target.exists() and target.samefile(source):
        raise CannotChangeError("The document stays as it is. Name a new file.")
    opened = OpenedDocument(_content_of(source))
    plan, wrong, unknown = Plan(opened, changes.parent), [], False
    for number, one in enumerate(_changes_in(changes), 1):
        try:
            plan.take(number, one)
        except CannotChangeError as error:
            wrong.append(f"Change {number}: {error}")
            unknown |= isinstance(error, UnknownChangeError)
    wrong += [plan.forms()] if unknown else []
    wrong = wrong or plan.conflicts()
    if wrong:
        raise CannotChangeError("\n".join(["Nothing was changed.", *wrong]))
    contents, check = Contents(opened), _Check(opened, plan)
    plan.carry_out()
    of_contents = contents.bring_along()
    content = opened.content()
    new = OpenedDocument(content)
    same = check.compared(new, contents)
    try:
        target.write_bytes(content)
    except OSError as error:
        why = error.strerror or type(error).__name__
        raise CannotChangeError(f"{target} cannot be written: {why}.") from None
    lines = [f"Made {target}", *plan.said, *of_contents, *new.remarks()]
    lines.append(f"{same} blocks are the same as before.")
    if len(new.blocks) != len(opened.blocks) or plan.gone or contents.gone:
        lines.append(
            f"It has {len(new.blocks)} blocks now. List them before you name one again."
        )
    return "\n".join(lines)


def _content_of(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        why = error.strerror or type(error).__name__
        raise CannotChangeError(f"{path} cannot be read: {why}.") from None


def _changes_in(path: Path) -> list[Any]:
    try:
        # A longer text can go over several lines there.
        changes = json.loads(_content_of(path).decode("utf-8-sig"), strict=False)
    except UnicodeDecodeError:
        raise CannotChangeError(f"{path} is no text in UTF-8.") from None
    except json.JSONDecodeError as error:
        where = f"line {error.lineno}, column {error.colno}"
        raise CannotChangeError(f"{path} is no JSON: {error.msg}, {where}.") from None
    changes = [changes] if isinstance(changes, dict) else changes
    if not isinstance(changes, list) or not changes:
        raise CannotChangeError(f"{path} holds no list of changes.")
    return changes


class _Check:
    """Compares the new document with the one before, and with what was asked for."""

    def __init__(self, opened: OpenedDocument, plan: Plan) -> None:
        self._opened = opened
        self._touched, self._gone = plan.touched(), set(plan.gone)
        self._texts = {
            element: _COUNTED.sub("", text) for element, text in plan.expected().items()
        }
        self._before = [_print(opened, block.element) for block in opened.blocks]

    def compared(self, new: OpenedDocument, contents: Contents) -> int:
        """Return how many blocks are the same as before.

        The tables of contents say themselves what went along with the headings. Raise
        ``CannotChangeError`` when a block is not the same that no change has named.
        """
        old, texts = self._opened, contents.texts.items()
        self._touched |= contents.touched
        self._gone |= contents.gone
        self._texts |= {line: _COUNTED.sub("", text) for line, text in texts}
        numbers = {block.element: block.number for block in old.blocks}
        now = [numbers.get(element) for element, _ in blocks_in(old.body)]
        order = [one for one in numbers.values() if one not in self._gone]
        wrong = [] if [one for one in now if one is not None] == order else ["order"]
        if len(now) != len(new.blocks):
            wrong.append(f"{len(new.blocks)} blocks and not {len(now)}")
        same = 0
        for block, number in zip(new.blocks, now, strict=False):
            if number is None or old.blocks[number - 1].element in self._touched:
                continue
            if _print(new, block.element) == self._before[number - 1]:
                same += 1
            else:
                wrong.append(f"block {number}")
        wrong += self._other_words(new) + contents.mistakes(new)
        if wrong:
            raise CannotChangeError(
                "Nothing was changed. The program made a mistake, and its check found"
                f" it: {', '.join(wrong)}."
            )
        return same

    def _other_words(self, new: OpenedDocument) -> list[str]:
        """Name the paragraphs that do not say what the changes ask for."""
        said = {text.element: new.marks.shown(text.raw) for text in new.texts()}
        pairs = zip(
            self._opened.body.iter(PARAGRAPH), new.body.iter(PARAGRAPH), strict=False
        )
        return [
            f'"{self._texts[old]}"'
            for old, one in pairs
            if old in self._texts
            and one in said
            and _COUNTED.sub("", said[one]) != self._texts[old]
        ]


def _print(opened: OpenedDocument, block: Element) -> bytes:
    """Return a block in a form in which two of them can be compared.

    What tells the end of a section and the ends of a range can move by itself.
    """
    copy = deepcopy(block)
    for one in list(copy.iter(SECTION, *RANGE_MARKS)):
        one.getparent().remove(one)
    for look in copy.findall(LOOK):
        if not len(look):
            copy.remove(look)
    relations = opened.document.part.rels
    for one in copy.iter():
        for name, relation in one.attrib.items():
            if name.startswith(_RELATION) and relation in relations:
                there = relations[relation]
                content = (
                    there.target_ref if there.is_external else there.target_part.blob
                )
                one.set(name, str(hash(content)))
    return etree.tostring(copy, method="c14n", exclusive=True)


def _next_step(document: Path) -> str:
    """Say how a change is made, for one who has only looked so far."""
    paths = (
        sys.argv[0],
        document.as_posix(),
        "../temp/changes.json",
        "../temp/new.docx",
    )
    return (
        "To change it, write a list of changes as SKILL.md shows them and run:"
        f" python {shlex.join(paths)}"
    )


def _part(text: str) -> tuple[int, int]:
    found = re.fullmatch(r"(\d+)(?:-(\d+))?", text)
    if found is None:
        raise argparse.ArgumentTypeError("name them as 7 or as 3-9")
    return int(found[1]), int(found[2] or found[1])


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Show the blocks of a Word document, or change them."
    )
    parser.add_argument(
        "document", type=Path, help="the document, which stays as it is"
    )
    parser.add_argument(
        "changes", type=Path, nargs="?", help="a list of changes in JSON"
    )
    parser.add_argument("target", type=Path, nargs="?", help="the new document")
    parser.add_argument("--blocks", type=_part, help="show these alone, such as 3-9")
    given = parser.parse_args(arguments)
    if given.changes is not None and given.target is None:
        parser.error("name the new document behind the changes")
    try:
        if given.changes is not None:
            print(change(given.document, given.changes, given.target))
        else:
            opened = OpenedDocument(_content_of(given.document))
            remarks = Contents(opened).remarks()
            print(shown(opened, given.document.name, given.blocks, remarks))
            print(_next_step(given.document))
    except CannotChangeError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
