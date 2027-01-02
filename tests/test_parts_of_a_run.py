"""The tests carry marks for what they start, and a run takes options of its own."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = """
import pytest

@pytest.fixture
def sandbox_image():
    pass

@pytest.fixture
def git_server():
    pass

@pytest.fixture
def whole_server():
    pass

@pytest.fixture
def worker(sandbox_image):
    pass

def test_in_a_sandbox(worker):
    pass

def test_with_git(git_server):
    pass

def test_of_everything(whole_server):
    pass

@pytest.mark.parametrize("number", range(4))
def test_any(number):
    pass

@pytest.mark.parametrize("git_server", ["one"])
def test_a_name(git_server):
    pass
"""
SETTINGS = """
[pytest]
addopts = --strict-markers
markers =
    sandbox
    git_server
    whole_server
"""
ALL = {
    "test_in_a_sandbox",
    "test_with_git",
    "test_of_everything",
    *(f"test_any[{number}]" for number in range(4)),
    "test_a_name[one]",
}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    shutil.copy(ROOT / "conftest.py", tmp_path)
    (tmp_path / "test_any.py").write_text(TESTS)
    (tmp_path / "pytest.ini").write_text(SETTINGS)
    return tmp_path


def _run(folder: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *options],
        cwd=folder,
        check=False,
        capture_output=True,
        text=True,
    )


def _collected(folder: Path, *options: str) -> tuple[int, list[str]]:
    """Return how pytest ended and the names of the tests that it would run."""
    done = _run(folder, "--collect-only", *options)
    lines = done.stdout.splitlines()
    return done.returncode, [one.split("::")[1] for one in lines if "::" in one]


@pytest.mark.parametrize(
    ("mark", "test"),
    [
        ("sandbox", "test_in_a_sandbox"),
        ("git_server", "test_with_git"),
        ("whole_server", "test_of_everything"),
    ],
)
def test_a_test_is_marked_by_what_it_starts(folder: Path, mark: str, test: str) -> None:
    assert _collected(folder, "-m", mark) == (0, [test])
    _, others = _collected(folder, "-m", f"not {mark}")
    assert set(others) == ALL - {test}


def test_the_parts_of_a_run_hold_every_test_once(folder: Path) -> None:
    parts = [_collected(folder, "--part", f"{one}/3")[1] for one in (1, 2, 3)]
    assert [len(part) for part in parts] == [3, 3, 2]
    assert sorted(sum(parts, [])) == sorted(ALL)


@pytest.mark.parametrize("side", ["private", "open"])
def test_a_run_says_whether_projects_are_private(folder: Path, side: str) -> None:
    (folder / "test_any.py").write_text(
        "from benethos_officina_server.shared.places import projects_are_private\n"
        f"def test_side():\n    assert projects_are_private() is {side == 'private'}\n"
    )
    done = _run(folder, "--projects", side)
    assert done.returncode == 0, done.stdout


@pytest.mark.parametrize("part", ["0/3", "4/3"])
def test_a_part_that_is_none_ends_the_run(folder: Path, part: str) -> None:
    assert _collected(folder, "--part", part)[0] == pytest.ExitCode.USAGE_ERROR
