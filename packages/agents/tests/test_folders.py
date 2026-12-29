"""The folders of the package: which of them may import which.

The README of the package describes the folders. A new folder is entered in
``IMPORTS``.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import get_args

import pytest

import agent_xt_agents
from agent_xt_agents.tools.table import tools_for
from agent_xt_common.descriptions.agent_types import AgentType, Tool
from agent_xt_common.messaging.turns import Briefing

PACKAGE = "agent_xt_agents"
SOURCE = Path(agent_xt_agents.__file__).parent

# What the modules of a folder may import from this package, beside those of
# their own folder.
IMPORTS = {
    "tools": {"shared"},
    "connection": {"shared"},
    "turns": {"agent", "connection", "shared", "tools"},
    "shared": set[str](),
}
# The modules beside the folders.
TOP = {"__init__", "agent", "command", "models"}


def _refused(folder: str, source: str) -> set[str]:
    """Return the imports from this package that a folder does not allow."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            # An import without a package name would hide where it leads.
            assert node.level == 0, "an import is relative"
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    allowed = tuple(f"{PACKAGE}.{part}." for part in IMPORTS[folder] | {folder})
    return {
        name
        for name in names
        if name.split(".")[0] == PACKAGE and not f"{name}.".startswith(allowed)
    }


def _modules() -> list[tuple[str, Path]]:
    return [(one, file) for one in IMPORTS for file in (SOURCE / one).rglob("*.py")]


def test_every_module_is_in_a_folder_or_at_the_top() -> None:
    entries = {entry for entry in SOURCE.iterdir() if entry.name != "__pycache__"}
    assert {entry.name for entry in entries if entry.is_dir()} == set(IMPORTS)
    assert {entry.stem for entry in entries if entry.suffix == ".py"} == TOP
    assert {folder for folder, _ in _modules()} == set(IMPORTS)


@pytest.mark.parametrize(
    ("folder", "file"),
    _modules(),
    ids=lambda value: (
        value.relative_to(SOURCE).as_posix() if isinstance(value, Path) else ""
    ),
)
def test_a_module_imports_only_what_its_folder_may(folder: str, file: Path) -> None:
    assert _refused(folder, file.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize(
    ("folder", "line", "refused"),
    [
        ("tools", "from agent_xt_agents.turns.reporting import called", True),
        ("tools", "from agent_xt_agents.connection.opening import connect", True),
        ("tools", "from agent_xt_agents import agent", True),
        ("connection", "from agent_xt_agents.tools.calls import Tree", True),
        ("turns", "import agent_xt_agents.command", True),
        ("shared", "from agent_xt_agents.connection.errors import broken", True),
        ("shared", "from agent_xt_agents.models import model_for", True),
        ("tools", "from agent_xt_agents.shared.errors import TurnOverError", False),
        ("turns", "from agent_xt_agents.tools.calls import Tree", False),
        ("turns", "from agent_xt_agents.agent import RunnableAgent", False),
        ("tools", "from agent_xt_agents.tools import files", False),
    ],
)
def test_an_import_against_the_folders_is_found(
    folder: str, line: str, refused: bool
) -> None:
    assert bool(_refused(folder, line)) == refused


def test_the_table_has_every_tool_of_the_contract() -> None:
    # These two and the one for commands follow with the tools themselves.
    missing = {"write_file", "change_file", "run_command"}
    names = tuple(name for name in get_args(Tool) if name not in missing)
    kind = AgentType(
        name="reader",
        description="Reads.",
        model="default",
        tools=names,
        spawns=(),
        instructions="Read.",
    )
    briefing = Briefing.model_construct(type=kind, spawns=())
    found = [tool.__name__ for tool in tools_for(briefing)]
    assert found == [*names, "ask_above"]
