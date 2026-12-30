"""The programs of the skills, for the tests of this folder."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from version_sources import Repository, Sources
from word_pieces import Word

SKILLS = Path(__file__).resolve().parent.parent / "config/skills"


@contextmanager
def _program(skill: str, name: str, parts: str) -> Iterator[ModuleType]:
    """Load a program as Python runs it: with its own folder in front."""
    before, writes = set(sys.modules), sys.dont_write_bytecode
    folder = str(SKILLS / skill / "scripts")
    sys.path.insert(0, folder)
    sys.dont_write_bytecode = True
    try:
        yield importlib.import_module(name)
    finally:
        sys.path.remove(folder)
        sys.dont_write_bytecode = writes
        for module in set(sys.modules) - before:
            if module.partition(".")[0] in (name, parts):
                del sys.modules[module]


@pytest.fixture(scope="module")
def program() -> Iterator[ModuleType]:
    """Return the program that changes Word documents."""
    with _program("word-document", "change_document", "word") as module:
        yield module


@pytest.fixture
def word(
    program: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Word:
    return Word(program, tmp_path, capsys)


@pytest.fixture(scope="module")
def versions() -> Iterator[ModuleType]:
    """Return the program that lists what a repository pins."""
    with _program("refresh-dependencies", "versions", "pinned") as module:
        yield module


@pytest.fixture
def part(versions: ModuleType, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], Any]:
    """Return a part of that program by its name. It waits for no second try."""
    monkeypatch.setattr(importlib.import_module("pinned.asking"), "_PAUSE", 0)
    return lambda name: importlib.import_module(f"pinned.{name}")


@pytest.fixture
def sources() -> Sources:
    return Sources()


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    return Repository(tmp_path)


@pytest.fixture
def run(
    versions: ModuleType,
    part: Callable[[str], Any],
    sources: Sources,
    repository: Repository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Callable[..., str]:
    """Return a function that runs the program and returns what it prints."""

    def run(*arguments: str, code: int = 0) -> str:
        monkeypatch.chdir(repository.top)
        assert versions.main(arguments, sources) == code
        printed = capsys.readouterr()
        return str(printed.err if code else printed.out)

    return run
