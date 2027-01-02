"""The folders of the package: which part may import which.

The README of the package describes them. A new folder or a new module beside
the folders is entered in ``IMPORTS``.
"""

from __future__ import annotations

import ast
from graphlib import TopologicalSorter
from pathlib import Path

import pytest

import benethos_officina_common

PACKAGE = "benethos_officina_common"
SOURCE = Path(benethos_officina_common.__file__).parent

# What each folder, and each module beside the folders, may import from this
# package. A module of a folder may import its neighbours too.
IMPORTS: dict[str, set[str]] = {
    "texts": set(),
    "forms_of_secrets": set(),
    "links": set(),
    "states": set(),
    "messages": {"texts"},
    "descriptions": {"messages", "texts"},
    "messaging": {"descriptions", "messages", "texts"},
    "results": {"messaging", "states", "texts", "users"},
    "runs": {"messaging", "projects", "states", "texts", "users"},
    "threads": {"results", "runs", "states", "texts", "users"},
    "projects": {"descriptions", "messaging", "states", "texts", "users"},
    "skills": set(),
    "system": {
        "descriptions",
        "messaging",
        "projects",
        "states",
        "texts",
        "users",
    },
    "lists": {"messaging", "projects", "states", "threads", "users"},
    "points": {"messaging", "states", "users"},
    "stored_events": {"messaging", "users"},
    "users": {"texts"},
    "members": {"users"},
}


def _refused(part: str, source: str) -> set[str]:
    """Return the imports from this package that a part does not allow."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            # An import without a package name would hide where it leads.
            assert node.level == 0, "an import is relative"
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    allowed = tuple(f"{PACKAGE}.{one}." for one in IMPORTS[part] | {part})
    return {
        name
        for name in names
        if name.split(".")[0] == PACKAGE and not f"{name}.".startswith(allowed)
    }


def _modules() -> list[tuple[str, Path]]:
    """Return each module with its folder, or with its own name beside them."""
    files = [file for file in SOURCE.rglob("*.py") if file != SOURCE / "__init__.py"]
    return [(file.relative_to(SOURCE).with_suffix("").parts[0], file) for file in files]


def test_every_part_is_known() -> None:
    assert {part for part, _ in _modules()} == set(IMPORTS)


def test_the_parts_form_no_circle() -> None:
    TopologicalSorter(IMPORTS).prepare()


@pytest.mark.parametrize(
    ("part", "file"),
    _modules(),
    ids=lambda value: (
        value.relative_to(SOURCE).as_posix() if isinstance(value, Path) else ""
    ),
)
def test_a_module_imports_only_what_its_part_may(part: str, file: Path) -> None:
    assert _refused(part, file.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize(
    ("part", "line", "refused"),
    [
        (
            "descriptions",
            "from benethos_officina_common.messaging.events import Event",
            True,
        ),
        (
            "messages",
            "from benethos_officina_common.messaging.events import Event",
            True,
        ),
        ("messaging", "from benethos_officina_common.runs import Run", True),
        ("messaging", "from benethos_officina_common.messaging import events", False),
        (
            "messaging",
            "from benethos_officina_common.descriptions import workflows",
            False,
        ),
    ],
)
def test_an_import_against_the_folders_is_found(
    part: str, line: str, refused: bool
) -> None:
    assert bool(_refused(part, line)) == refused
