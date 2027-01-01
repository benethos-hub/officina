"""The parts of the package: which of them may import which.

A part is a folder, or one of the modules beside the folders. The README of the
package describes them. A new part is entered in ``IMPORTS``.
"""

from __future__ import annotations

import ast
from graphlib import TopologicalSorter
from pathlib import Path
from typing import get_args

import pytest

import benethos_officina_worker
from benethos_officina_common.descriptions.agent_types import AgentType, Tool
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.tools.table import tools_for
from given_messages import given, usual

PACKAGE = "benethos_officina_worker"
SOURCE = Path(benethos_officina_worker.__file__).parent

# What the modules of a part may import from this package, beside those of
# their own part.
IMPORTS = {
    "command": {
        "connection",
        "copies",
        "files",
        "models",
        "shared",
        "turns",
    },
    "models": {"shared"},
    "tools": {"commands", "reading", "shared", "web"},
    "commands": {"shared"},
    "connection": {"shared"},
    "copies": {"shared"},
    "files": {"shared"},
    "reading": {"shared"},
    "turns": {
        "commands",
        "connection",
        "copies",
        "files",
        "models",
        "reading",
        "shared",
        "tools",
        "web",
    },
    "web": {"shared"},
    "shared": set[str](),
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
        ("tools", "from benethos_officina_worker.turns.reporting import called", True),
        (
            "tools",
            "from benethos_officina_worker.connection.opening import connect",
            True,
        ),
        ("tools", "from benethos_officina_worker import models", True),
        ("connection", "from benethos_officina_worker.tools.calls import Tree", True),
        ("turns", "import benethos_officina_worker.command", True),
        (
            "shared",
            "from benethos_officina_worker.connection.errors import broken",
            True,
        ),
        ("shared", "from benethos_officina_worker.models import model_for", True),
        (
            "tools",
            "from benethos_officina_worker.shared.errors import TurnOverError",
            False,
        ),
        ("turns", "from benethos_officina_worker.tools.calls import Tree", False),
        (
            "turns",
            "from benethos_officina_worker.turns.agent import RunnableAgent",
            False,
        ),
        ("tools", "from benethos_officina_worker.tools import files", False),
    ],
)
def test_an_import_against_the_parts_is_found(
    part: str, line: str, refused: bool
) -> None:
    assert bool(_refused(part, line)) == refused


def test_the_program_that_opens_files_and_the_worker_stay_apart() -> None:
    """It runs in a container, which has the libraries and no part of the worker."""
    place = f"{PACKAGE}.reading.program"
    shared = (f"{place}.answers.", f"{place}.kinds.")
    for file in SOURCE.rglob("*.py"):
        names = {
            f"{node.module}.{alias.name}"
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8")))
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        own = {name for name in names if name.startswith(f"{PACKAGE}.")}
        if file.parent == SOURCE / "reading" / "program":
            assert all(name.startswith(f"{place}.") for name in own), file
            assert not any(
                name.startswith("benethos_officina_common") for name in names
            ), file
        else:
            of_it = {name for name in own if name.startswith(f"{place}.")}
            assert all(name.startswith(shared) for name in of_it), file


def test_the_table_has_every_tool_of_the_contract() -> None:
    names = get_args(Tool)
    kind = given(
        AgentType,
        name="reader",
        description="Reads.",
        model="default",
        tools=names,
        spawns=(),
        workplace="own",
        checks="careful",
        instructions="Read.",
    )
    briefing = Briefing.model_construct(
        **usual(Briefing, type=kind, spawns=(), console=None)
    )
    found = [tool.__name__ for tool in tools_for(briefing)]
    assert found == [*names, "ask_above"]


def test_one_module_alone_knows_the_gateway_and_the_providers() -> None:
    signs = ("litellm", "pydantic_ai.providers", "models.anthropic", "models.openai")
    knowing = {
        file.relative_to(SOURCE).as_posix()
        for file in SOURCE.rglob("*.py")
        if any(sign in file.read_text(encoding="utf-8").lower() for sign in signs)
    }
    assert knowing == {"models.py"}
