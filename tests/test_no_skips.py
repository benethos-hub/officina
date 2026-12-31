"""A run that is meant to skip nothing fails when a test is skipped."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = """
import pytest

@pytest.mark.skipif(True, reason="needs another system")
def test_by_a_mark():
    pass

def test_by_a_call():
    pytest.skip("needs a link")

@pytest.fixture
def server():
    pytest.skip("needs a server")

def test_by_a_fixture(server):
    pass

@pytest.mark.xfail
def test_expected_to_fail():
    raise AssertionError

def test_that_passes():
    pass
"""


@pytest.mark.parametrize("no_skips", [False, True])
def test_a_skipped_test_fails_when_none_may_be_skipped(
    no_skips: bool, tmp_path: Path
) -> None:
    shutil.copy(ROOT / "conftest.py", tmp_path)
    (tmp_path / "test_any.py").write_text(TESTS)
    variables = {**os.environ, "OFFICINA_NO_SKIPS": "1" if no_skips else ""}
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-rf", "-p", "no:cacheprovider", "."],
        cwd=tmp_path,
        env=variables,
        check=False,
        capture_output=True,
        text=True,
    )
    counts = done.stdout.splitlines()[-1]
    if no_skips:
        # What a mark or a fixture skips never begins, so pytest calls it an error.
        assert "1 failed, 1 passed, 1 xfailed, 2 errors" in counts
        # Whoever reads the list learns why.
        for reason in ("needs another system", "needs a link", "needs a server"):
            assert reason in done.stdout
        assert done.returncode == 1
    else:
        assert "1 passed, 3 skipped, 1 xfailed" in counts
        assert done.returncode == 0
