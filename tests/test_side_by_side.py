"""The tests share four processes on GitHub, and run in one elsewhere."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = """
import os

import pytest

@pytest.mark.parametrize("number", range(8))
def test_any(number):
    assert ("PYTEST_XDIST_WORKER" in os.environ) == {shared}
"""


def _options_of_the_project() -> list[str]:
    with (ROOT / "pyproject.toml").open("rb") as file:
        options: str = tomllib.load(file)["tool"]["pytest"]["ini_options"]["addopts"]
    return options.split()


@pytest.mark.parametrize(
    ("on_github", "options", "shared"),
    [(True, [], True), (True, ["-n", "0"], False), (False, [], False)],
)
def test_only_a_run_on_github_shares_the_tests(
    on_github: bool, options: list[str], shared: bool, tmp_path: Path
) -> None:
    shutil.copy(ROOT / "conftest.py", tmp_path)
    (tmp_path / "test_any.py").write_text(TESTS.format(shared=shared))
    # This test can run in one of the processes itself, and its coverage be measured.
    own = {"GITHUB_ACTIONS", "PYTEST_XDIST_WORKER", "COVERAGE_FILE"}
    variables = {name: value for name, value in os.environ.items() if name not in own}
    if on_github:
        variables["GITHUB_ACTIONS"] = "true"
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]
        + [*_options_of_the_project(), "--cov=.", *options, "."],
        cwd=tmp_path,
        env=variables,
        check=False,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "8 passed" in done.stdout
    assert "TOTAL" in done.stdout
    assert ("4 workers [8 items]" in done.stdout) == shared
