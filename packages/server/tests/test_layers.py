"""The layers of the server: who may call whom, and which libraries each knows.

The README of the package describes the layers. A new folder is entered in
``CALLS``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import agent_xt_server

PACKAGE = "agent_xt_server"
SOURCE = Path(agent_xt_server.__file__).parent

# What the modules of each layer may import from this package, beside the
# modules of their own layer.
CALLS = {
    "web": {"domain"},
    "intake": {"domain", "data.connection", "data.consumer", "data.stream"},
    "domain": {"data"},
    "data": set[str](),
}
# The modules above the layers.
ABOVE = {"__init__", "command", "service", "settings"}

HTTP = {"fastapi", "starlette", "uvicorn", "websockets", "httpx"}
SQL = {"sqlalchemy", "alembic", "psycopg"}
NATS = {"nats"}
MUST_NOT_KNOW = {
    "web": SQL | NATS,
    "intake": HTTP | SQL,
    "domain": HTTP | SQL | NATS,
    "data": HTTP,
}


def _imports(source: str) -> set[str]:
    """Return the full name of everything that a module imports."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            # An import without a package name would hide where it leads.
            assert node.level == 0, "an import is relative"
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def _refused(layer: str, source: str) -> set[str]:
    """Return the imports of a module that its layer does not allow."""
    allowed = {f"{PACKAGE}.{part}." for part in CALLS[layer] | {layer}}
    refused = set()
    for name in _imports(source):
        library = name.split(".")[0]
        if library == PACKAGE:
            if not any(f"{name}.".startswith(part) for part in allowed):
                refused.add(name)
        elif library in MUST_NOT_KNOW[layer]:
            refused.add(name)
    return refused


def _modules() -> list[tuple[str, Path]]:
    return [(layer, file) for layer in CALLS for file in (SOURCE / layer).rglob("*.py")]


def test_every_module_belongs_to_a_layer_or_stands_above() -> None:
    entries = {entry for entry in SOURCE.iterdir() if entry.name != "__pycache__"}
    assert {entry.name for entry in entries if entry.is_dir()} == set(CALLS)
    assert {entry.stem for entry in entries if entry.suffix == ".py"} == ABOVE
    assert {layer for layer, _ in _modules()} == set(CALLS)


@pytest.mark.parametrize(
    ("layer", "file"),
    _modules(),
    ids=lambda value: (
        value.relative_to(SOURCE).as_posix() if isinstance(value, Path) else ""
    ),
)
def test_a_module_imports_only_what_its_layer_may(layer: str, file: Path) -> None:
    assert _refused(layer, file.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize(
    ("layer", "line"),
    [
        ("data", "from agent_xt_server.domain.runs import Runs"),
        ("data", "import fastapi"),
        ("domain", "from agent_xt_server.web.app import create_app"),
        ("domain", "from agent_xt_server.service import serve"),
        ("domain", "from sqlalchemy.exc import IntegrityError"),
        ("domain", "import nats"),
        ("web", "from agent_xt_server.data.database import Database"),
        ("web", "from agent_xt_server.intake.events import Intake"),
        ("web", "from agent_xt_server import data"),
        ("intake", "from agent_xt_server.data.database import Database"),
        ("intake", "import uvicorn"),
    ],
)
def test_an_import_against_the_layers_is_found(layer: str, line: str) -> None:
    assert len(_refused(layer, line)) == 1


@pytest.mark.parametrize(
    ("layer", "line"),
    [
        ("web", "from agent_xt_server.domain import reading"),
        ("intake", "from agent_xt_server.data.stream import create_stream"),
        ("domain", "from agent_xt_server.data.database import Database"),
        ("data", "import nats"),
    ],
)
def test_an_import_along_the_layers_is_allowed(layer: str, line: str) -> None:
    assert _refused(layer, line) == set()
