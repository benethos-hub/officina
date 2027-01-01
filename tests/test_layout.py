"""The layout of the repository.

Each test holds one rule on the folders, on the packages or on the size
of a module. A new package is entered in ``PYTHON_PACKAGES``, in
``MAY_IMPORT`` and in the lists of the root ``pyproject.toml``. The tests
below fail until they agree.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ROOT / "packages"

# The folder of each Python package and the name it is imported under.
PYTHON_PACKAGES = {
    "common": "benethos_officina_common",
    "server": "benethos_officina_server",
    "client": "benethos_officina_client",
    "worker": "benethos_officina_worker",
}
# Which of the other Python packages the source of each may import. It names them as
# its dependencies too.
MAY_IMPORT: dict[str, set[str]] = {
    "common": set(),
    "server": {"common"},
    "client": {"common"},
    "worker": {"common"},
}
# The packages whose tests mypy reads.
TYPED_TESTS = {"common", "client"}
# Folders under packages/ that are not a Python package.
OTHER_PACKAGES = {"frontend"}
# The state of the project. The main README says what follows from it.
STATE = "Development Status :: 2 - Pre-Alpha"
# The versions of Python that the packages are tried on, the lowest one first.
PYTHONS = ("3.11", "3.12", "3.13", "3.14", "3.15")

MAX_LINES = 500

# Libraries that are imported under another name than their own.
IMPORTED_AS = {"nats": "nats-py", "yaml": "pyyaml"}
# Imports that a package does not have to declare. FastAPI is built on Starlette.
NOT_DECLARED = {"server": {"starlette"}}
# This program of the worker runs in the sandbox, with the libraries of its image.
IN_SANDBOX = "reading/program/"


def _toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as file:
        return tomllib.load(file)


def _modules() -> list[Path]:
    return sorted(PACKAGES.glob("*/src/**/*.py"))


def test_packages_holds_the_known_folders() -> None:
    found = {entry.name for entry in PACKAGES.iterdir() if entry.is_dir()}
    assert found == set(PYTHON_PACKAGES) | OTHER_PACKAGES


@pytest.mark.parametrize("folder", sorted(set(PYTHON_PACKAGES) | OTHER_PACKAGES))
def test_a_package_has_a_readme(folder: str) -> None:
    assert (PACKAGES / folder / "README.md").is_file()


@pytest.mark.parametrize(("folder", "name"), sorted(PYTHON_PACKAGES.items()))
def test_a_python_package_has_its_parts(folder: str, name: str) -> None:
    package = PACKAGES / folder
    source = package / "src" / name
    assert (package / "pyproject.toml").is_file()
    assert (source / "__init__.py").is_file()
    # The marker that tells a type checker the package carries its types.
    assert (source / "py.typed").is_file()
    assert (package / "tests").is_dir()


@pytest.mark.parametrize(("folder", "name"), sorted(PYTHON_PACKAGES.items()))
def test_a_python_package_is_named_after_its_folder(folder: str, name: str) -> None:
    settings = _toml(PACKAGES / folder / "pyproject.toml")
    assert settings["project"]["name"] == f"benethos-officina-{folder}"
    assert name == f"benethos_officina_{folder}"
    wheel = settings["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["packages"] == [f"src/{name}"]


@pytest.mark.parametrize("folder", sorted(PYTHON_PACKAGES))
def test_a_python_package_names_its_state_and_its_pythons(folder: str) -> None:
    project = _toml(PACKAGES / folder / "pyproject.toml")["project"]
    pythons = [f"Programming Language :: Python :: {one}" for one in PYTHONS]
    assert project["classifiers"] == [STATE, *pythons]
    assert project["requires-python"] == f">={PYTHONS[0]}"


def test_the_checks_read_the_code_as_the_lowest_python() -> None:
    tool = _toml(ROOT / "pyproject.toml")["tool"]
    assert tool["mypy"]["python_version"] == PYTHONS[0]
    assert tool["ruff"]["target-version"] == f"py{PYTHONS[0].replace('.', '')}"


def test_the_workspace_lists_every_python_package() -> None:
    tool = _toml(ROOT / "pyproject.toml")["tool"]
    folders = sorted(PYTHON_PACKAGES)
    distributions = {f"benethos-officina-{folder}" for folder in folders}

    assert set(tool["uv"]["sources"]) == distributions
    assert set(tool["coverage"]["run"]["source"]) == set(PYTHON_PACKAGES.values())
    tests = {f"packages/{folder}/tests" for folder in folders}
    assert set(tool["pytest"]["ini_options"]["testpaths"]) == tests | {"tests"}
    sources = {f"packages/{folder}/src" for folder in folders}
    read = sources | {f"packages/{folder}/tests" for folder in TYPED_TESTS} | {"tests"}
    assert set(tool["mypy"]["files"]) == read
    assert set(tool["mypy"]["mypy_path"]) == sources | {"tests"}


def test_the_workspace_leaves_out_what_is_not_a_python_package() -> None:
    workspace = _toml(ROOT / "pyproject.toml")["tool"]["uv"]["workspace"]
    excluded = {f"packages/{folder}" for folder in OTHER_PACKAGES}
    assert set(workspace["exclude"]) == excluded


def _imported(source: str) -> set[str]:
    """Return the first part of every name that a module imports."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names.add(node.module or "")
    return {name.split(".")[0] for name in names}


def _refused(folder: str, source: str) -> set[str]:
    """Return the packages that a source imports and its own package may not."""
    allowed = {PYTHON_PACKAGES[one] for one in MAY_IMPORT[folder] | {folder}}
    return _imported(source) & set(PYTHON_PACKAGES.values()) - allowed


@pytest.mark.parametrize(
    "module", _modules(), ids=lambda path: path.relative_to(ROOT).as_posix()
)
def test_a_module_imports_only_the_packages_that_it_may(module: Path) -> None:
    folder = module.relative_to(PACKAGES).parts[0]
    assert _refused(folder, module.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize("folder", ["common", "client", "worker"])
def test_an_import_of_the_server_is_found(folder: str) -> None:
    name = "benethos_officina_server"
    for line in (f"import {name}.command", f"from {name}.data import storage"):
        assert _refused(folder, line) == {name}
        assert _refused("server", line) == set()


@pytest.mark.parametrize("folder", sorted(PYTHON_PACKAGES))
def test_a_package_depends_on_the_packages_that_it_may_import(folder: str) -> None:
    needs = _toml(PACKAGES / folder / "pyproject.toml")["project"]["dependencies"]
    begin = "benethos-officina-"
    own = {need.removeprefix(begin) for need in needs if need.startswith(begin)}
    assert own == MAY_IMPORT[folder]


def _imports_nats(module: Path) -> bool:
    return "nats" in _imported(module.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("folder", "name"), sorted(PYTHON_PACKAGES.items()))
def test_a_python_package_declares_what_it_imports(folder: str, name: str) -> None:
    source = PACKAGES / folder / "src" / name
    imported: set[str] = set()
    for module in source.rglob("*.py"):
        if not module.relative_to(source).as_posix().startswith(IN_SANDBOX):
            imported |= _imported(module.read_text(encoding="utf-8"))
    imported -= {name, *sys.stdlib_module_names}
    used = {IMPORTED_AS.get(one, one.replace("_", "-")) for one in imported}
    needs = _toml(PACKAGES / folder / "pyproject.toml")["project"]["dependencies"]
    declared = {re.split(r"[^\w.-]", need)[0].lower() for need in needs}
    assert used - declared - NOT_DECLARED.get(folder, set()) == set()


def test_one_folder_of_the_worker_speaks_nats_and_none_of_the_client() -> None:
    speaking = {module for module in _modules() if _imports_nats(module)}
    worker = PACKAGES / "worker" / "src" / "benethos_officina_worker"
    own = {one.relative_to(worker) for one in speaking if one.is_relative_to(worker)}
    assert {one.parts[0] for one in own} == {"connection"}
    client = PACKAGES / "client"
    assert not {one for one in speaking if one.is_relative_to(client)}
    needs = _toml(client / "pyproject.toml")["project"]["dependencies"]
    assert not [need for need in needs if need.startswith("nats")]


def test_there_are_modules_to_measure() -> None:
    assert len(_modules()) >= len(PYTHON_PACKAGES)


@pytest.mark.parametrize(
    "module", _modules(), ids=lambda path: path.relative_to(ROOT).as_posix()
)
def test_a_module_has_at_most_500_lines(module: Path) -> None:
    lines = module.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= MAX_LINES
