"""The code does the same in each version of Python that the project supports.

Two things differ between them. On GitHub only the newest of each line is tried, and on
Linux alone.

- Some do not agree on a group of a pattern that is repeated with a plus behind it,
  as in ``(a|b)*+``. An atomic group does the same in all of them, as in ``(?>a|b)*``.
- Before Python 3.15 the system chooses the encoding of a text when a call names none.
  Windows takes one that does not know every sign.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from benethos_officina_server.domain.catalog import read_catalog

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
CODE = ("packages/*/src", "packages/*/scripts", "config/skills/*/scripts")

REPEATED = re.compile(r"\)([*+?]|\{[\d,]+\})\+")
OF_A_TEXT = re.compile(r"[rwax]t?\+?t?")
PROGRAMS = {"run", "Popen", "call", "check_call", "check_output"}


def _nodes() -> Iterator[tuple[str, ast.AST]]:
    for file in (one for folder in CODE for one in ROOT.glob(f"{folder}/**/*.py")):
        where = file.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            yield where, node


def _texts() -> Iterator[tuple[str, str]]:
    for where, node in _nodes():
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield where, node.value
    for check in read_catalog(CONFIG).checks:
        for rule in (*check.allow, *check.refuse):
            yield f"config/checks/{check.name}.md", rule


def test_no_pattern_repeats_a_group_with_a_plus_behind_it() -> None:
    texts = list(_texts())
    # Each of the places is read.
    for place in ("packages/worker/", "config/skills/", "config/checks/"):
        assert any(where.startswith(place) for where, _ in texts), place
    assert [one for one in texts if REPEATED.search(one[1])] == []


@pytest.mark.parametrize(
    ("pattern", "found"),
    [
        ("(a|b)*+", True),
        ("(?:a|b)++", True),
        ("(a)?+", True),
        ("(a){1,3}+", True),
        ("(?>a|b)*", False),
        (r"\S*+", False),
        ("[ab]++", False),
    ],
)
def test_the_test_knows_such_a_pattern(pattern: str, found: bool) -> None:
    assert bool(REPEATED.search(pattern)) is found


def _leaves_the_encoding_open(call: ast.Call) -> bool:
    """Say whether a call reads or writes text and names no encoding."""
    words = {word.arg: word.value for word in call.keywords}
    of_a_thing = isinstance(call.func, ast.Attribute)
    name = getattr(call.func, "attr" if of_a_thing else "id", "")
    if "encoding" in words:
        return False
    if name in {"read_text", "write_text"}:
        # The encoding can stand behind the text.
        return len(call.args) < (1 if name == "read_text" else 2)
    if name in PROGRAMS:
        return bool(words.keys() & {"text", "universal_newlines"})
    if name not in {"open", "fdopen"}:
        return False
    # The mode of a path stands in front, that of a function behind the file.
    place = 0 if of_a_thing and name == "open" else 1
    mode = words.get("mode", next(iter(call.args[place:]), None))
    if mode is None:
        return len(call.args) == place
    return isinstance(mode, ast.Constant) and bool(OF_A_TEXT.fullmatch(str(mode.value)))


def _open_ones(nodes: Iterator[tuple[str, ast.AST]]) -> list[str]:
    found, awaited = {}, set()
    for where, node in nodes:
        # No call that is awaited is one of these.
        if isinstance(node, ast.Await):
            awaited.add(node.value)
        elif isinstance(node, ast.Call) and _leaves_the_encoding_open(node):
            found[node] = f"{where}:{node.lineno}"
    return [place for node, place in found.items() if node not in awaited]


def test_every_call_that_reads_or_writes_text_names_the_encoding() -> None:
    assert _open_ones(_nodes()) == []


@pytest.mark.parametrize(
    ("call", "found"),
    [
        ("path.read_text()", True),
        ("path.read_text('utf-8')", False),
        ("path.write_text(text)", True),
        ("path.write_text(text, encoding='utf-8')", False),
        ("open(path)", True),
        ("open(path, 'a')", True),
        ("open(path, 'rb')", False),
        ("path.open()", True),
        ("path.open('w')", True),
        ("path.open(mode='r+')", True),
        ("path.open('xb')", False),
        ("os.fdopen(number, 'w')", True),
        ("os.fdopen(number, 'wb')", False),
        ("subprocess.run(words, text=True)", True),
        ("subprocess.run(words, text=True, encoding='utf-8')", False),
        ("subprocess.run(words)", False),
        # These open no text.
        ("os.open(path, flags)", False),
        ("archive.open(entry, 'w')", False),
        ("read_text(folder, 'a.txt')", False),
        ("await consumer.open()", False),
    ],
)
def test_the_test_knows_such_a_call(call: str, found: bool) -> None:
    nodes = (("a.py", node) for node in ast.walk(ast.parse(call)))
    assert bool(_open_ones(nodes)) is found
