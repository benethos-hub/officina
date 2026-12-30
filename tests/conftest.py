"""The program that changes Word documents, for the tests of this folder."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from word_pieces import Word

SKILL = Path(__file__).resolve().parent.parent / "config/skills/word-document"


@pytest.fixture(scope="module")
def program() -> Iterator[ModuleType]:
    """Return the program as Python runs it: with its own folder in front."""
    before, writes = set(sys.modules), sys.dont_write_bytecode
    sys.path.insert(0, str(SKILL / "scripts"))
    sys.dont_write_bytecode = True
    try:
        yield importlib.import_module("change_document")
    finally:
        sys.path.remove(str(SKILL / "scripts"))
        sys.dont_write_bytecode = writes
        for name in set(sys.modules) - before:
            if name.partition(".")[0] in ("change_document", "word"):
                del sys.modules[name]


@pytest.fixture
def word(
    program: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Word:
    return Word(program, tmp_path, capsys)
