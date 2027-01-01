"""A pattern means the same in each version of Python that the project supports.

Some of them do not agree on a group that is repeated with a plus behind it, as in
``(a|b)*+``. On GitHub only the newest of each line is tried. An atomic group does the
same in all of them, as in ``(?>a|b)*``.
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


def _in_the_code() -> Iterator[tuple[str, str]]:
    for file in (one for folder in CODE for one in ROOT.glob(f"{folder}/**/*.py")):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield file.relative_to(ROOT).as_posix(), node.value


def _in_the_checks() -> Iterator[tuple[str, str]]:
    for check in read_catalog(CONFIG).checks:
        for rule in (*check.allow, *check.refuse):
            yield f"config/checks/{check.name}.md", rule


def test_no_pattern_repeats_a_group_with_a_plus_behind_it() -> None:
    texts = [*_in_the_code(), *_in_the_checks()]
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
