"""The layers of the server: who may call whom, and which libraries each knows.

The README of the package describes the layers and the folders inside them. A
new layer is entered in ``CALLS`` and a new folder of a layer in ``FOLDERS``.
"""

from __future__ import annotations

import ast
from graphlib import TopologicalSorter
from pathlib import Path

import pytest

import benethos_officina_server

PACKAGE = "benethos_officina_server"
SOURCE = Path(benethos_officina_server.__file__).parent
README = Path(__file__).parents[1] / "README.md"

# What the modules of each layer may import from this package, beside the
# modules of their own layer.
CALLS = {
    "web": {"domain", "shared"},
    "intake": {"domain", "data.messaging", "shared"},
    "domain": {"data", "shared"},
    "data": {"shared"},
    # No layer, but what they share.
    "shared": set[str](),
}
# The folders inside a layer, and which of their neighbours each may import.
# The modules beside the folders import none of them.
FOLDERS: dict[str, dict[str, set[str]]] = {
    "domain": {
        "chats": {"projects", "runs"},
        "console": {"memory", "projects", "runs", "tree"},
        "memory": {"points", "runs", "tree"},
        "points": set(),
        "projects": {"points", "runs"},
        "runs": {"points"},
        "tree": {"runs"},
        "turns": {"chats", "console", "memory", "projects", "runs", "tree"},
        "users": {"chats"},
    },
    "data": {"storage": set(), "messaging": set()},
}
# The modules above the layers.
ABOVE = {"__init__", "command", "service"}

HTTP = {"fastapi", "starlette", "uvicorn", "websockets", "httpx"}
SQL = {"sqlalchemy", "alembic", "psycopg"}
NATS = {"nats"}
MUST_NOT_KNOW = {
    "web": SQL | NATS,
    "intake": HTTP | SQL,
    "domain": HTTP | SQL | NATS,
    "data": HTTP | SQL | NATS,
    "shared": HTTP | SQL | NATS,
    "data/storage": HTTP | NATS,
    "data/messaging": HTTP | SQL,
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


def _refused(place: str, source: str) -> set[str]:
    """Return the imports that a layer, or a folder inside it, does not allow."""
    layer, _, folder = place.partition("/")
    neighbours = FOLDERS.get(layer, {})
    closed = tuple(
        f"{PACKAGE}.{layer}.{one}."
        for one in neighbours.keys() - neighbours.get(folder, set()) - {folder}
    )
    allowed = {f"{PACKAGE}.{part}." for part in CALLS[layer] | {layer}}
    refused = set()
    for name in _imports(source):
        library = name.split(".")[0]
        if library == PACKAGE:
            full = f"{name}."
            if full.startswith(closed) or not full.startswith(tuple(allowed)):
                refused.add(name)
        elif library in MUST_NOT_KNOW.get(place, MUST_NOT_KNOW[layer]):
            refused.add(name)
    return refused


def _modules() -> list[tuple[str, Path]]:
    """Return each module below the layers with its layer and its folder there."""
    modules = []
    for layer in CALLS:
        for file in (SOURCE / layer).rglob("*.py"):
            inside = file.relative_to(SOURCE / layer).parts
            place = f"{layer}/{inside[0]}" if len(inside) > 1 else layer
            modules.append((place, file))
    return modules


def test_every_module_belongs_to_a_layer_or_stands_above() -> None:
    entries = {entry for entry in SOURCE.iterdir() if entry.name != "__pycache__"}
    assert {entry.name for entry in entries if entry.is_dir()} == set(CALLS)
    assert {entry.stem for entry in entries if entry.suffix == ".py"} == ABOVE
    folders = {f"{layer}/{one}" for layer in FOLDERS for one in FOLDERS[layer]}
    assert {place for place, _ in _modules()} == set(CALLS) | folders


@pytest.mark.parametrize("layer", FOLDERS)
def test_the_folders_of_a_layer_form_no_circle(layer: str) -> None:
    TopologicalSorter(FOLDERS[layer]).prepare()


def test_the_readme_names_every_folder_and_module_of_the_domain() -> None:
    text = README.read_text(encoding="utf-8")
    # Names such as `tasks` stand elsewhere too, so the modules count in one paragraph.
    beside = text.split("The modules beside these folders")[1].split("In `data`")[0]
    for folder in FOLDERS["domain"]:
        assert f"| `domain/{folder}` |" in text, folder
    for module in (SOURCE / "domain").glob("*.py"):
        if module.stem != "__init__":
            assert f"`{module.stem}`" in beside, module.stem


@pytest.mark.parametrize(
    ("place", "file"),
    _modules(),
    ids=lambda value: (
        value.relative_to(SOURCE).as_posix() if isinstance(value, Path) else ""
    ),
)
def test_a_module_imports_only_what_its_place_may(place: str, file: Path) -> None:
    assert _refused(place, file.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize(
    ("layer", "line"),
    [
        ("data", "from benethos_officina_server.domain.runs.runs import Runs"),
        ("data", "import fastapi"),
        ("domain", "from benethos_officina_server.web.app import create_app"),
        ("domain", "from benethos_officina_server.service import serve"),
        ("domain", "from sqlalchemy.exc import IntegrityError"),
        ("domain", "import nats"),
        ("web", "from benethos_officina_server.data.storage.database import Database"),
        ("web", "from benethos_officina_server.intake.events import Intake"),
        ("web", "from benethos_officina_server import data"),
        (
            "intake",
            "from benethos_officina_server.data.storage.database import Database",
        ),
        (
            "intake",
            "from benethos_officina_server.data.description_files import Description",
        ),
        ("shared", "from benethos_officina_server.domain.tasks import Tasks"),
        ("shared", "from benethos_officina_server.service import serve"),
        ("shared", "import sqlalchemy"),
        ("intake", "import uvicorn"),
        ("domain", "from benethos_officina_server.domain.runs.live import Live"),
        (
            "domain/runs",
            "from benethos_officina_server.domain.tree.waiting import after_turn",
        ),
        ("domain/tree", "from benethos_officina_server.domain.turns import events"),
        ("data", "import sqlalchemy"),
        ("data/storage", "import nats"),
        (
            "data/storage",
            "from benethos_officina_server.data.messaging.queue import TaskQueue",
        ),
        ("data/messaging", "from sqlalchemy import URL"),
    ],
)
def test_an_import_against_the_layers_is_found(layer: str, line: str) -> None:
    assert len(_refused(layer, line)) == 1


@pytest.mark.parametrize(
    ("layer", "line"),
    [
        ("web", "from benethos_officina_server.domain.runs import reading"),
        (
            "intake",
            "from benethos_officina_server.data.messaging.stream import create_stream",
        ),
        (
            "domain",
            "from benethos_officina_server.data.storage.database import Database",
        ),
        (
            "domain/turns",
            "from benethos_officina_server.domain.tree.waiting import after_turn",
        ),
        ("domain/tree", "from benethos_officina_server.domain.tasks import Tasks"),
        ("data/storage", "from benethos_officina_server.shared.records import Agent"),
        ("web", "from benethos_officina_server.shared.settings import Settings"),
        ("data/storage", "import sqlalchemy"),
        ("data/messaging", "import nats"),
    ],
)
def test_an_import_along_the_layers_is_allowed(layer: str, line: str) -> None:
    assert _refused(layer, line) == set()
