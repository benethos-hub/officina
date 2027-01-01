"""On GitHub a test runs in a job that offers all it needs, whatever that is.

A push to main starts the jobs of two workflows, and a night those of one. Jobs of a
shared workflow do not count. They have no server and skip what needs one.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
# A test without a mark can need these two, so each job offers them.
ALWAYS = {"OFFICINA_POSTGRES_TESTS", "OFFICINA_NATS_TESTS"}
SANDBOX, GIT_SERVER = "OFFICINA_SANDBOX_TESTS", "OFFICINA_GIT_SERVER_TESTS"
NEEDS = {
    "test_of_neither": set[str](),
    "test_in_a_sandbox": {SANDBOX},
    "test_with_git": {GIT_SERVER},
    "test_with_both": {SANDBOX, GIT_SERVER},
}
TESTS = """
import pytest

@pytest.fixture
def sandbox_image():
    pass

@pytest.fixture
def git_server():
    pass

def test_of_neither():
    pass

def test_in_a_sandbox(sandbox_image):
    pass

def test_with_git(git_server):
    pass

def test_with_both(sandbox_image, git_server):
    pass
"""


@dataclass(frozen=True)
class Job:
    """A job that runs tests: when, which of them and with what."""

    name: str
    at_night: bool
    chosen: tuple[str, ...]
    offers: frozenset[str]


def _jobs() -> list[Job]:
    found = []
    for file in ("ci.yml", "after-merge.yml"):
        text = (ROOT / ".github/workflows" / file).read_text(encoding="utf-8")
        for name, job in yaml.safe_load(text)["jobs"].items():
            for step in job.get("steps", ()):
                words = shlex.split(step.get("run", ""), comments=True)
                if "pytest" not in words:
                    continue
                at = words.index("-m") if "-m" in words else len(words)
                at_night = job.get("if") == "github.event_name == 'schedule'"
                chosen = tuple(words[at : at + 2])
                found.append(Job(name, at_night, chosen, frozenset(step["env"])))
    return found


@pytest.mark.parametrize("at_night", [False, True])
def test_each_test_runs_once_where_all_it_needs_is(
    tmp_path: Path, at_night: bool
) -> None:
    shutil.copy(ROOT / "conftest.py", tmp_path)
    (tmp_path / "test_any.py").write_text(TESTS)
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers =\n sandbox\n git_server\n")
    ran: list[str] = []
    for job in (one for one in _jobs() if one.at_night is at_night):
        command = [sys.executable, "-m", "pytest", "--collect-only", "-q", *job.chosen]
        done = subprocess.run(
            command, cwd=tmp_path, check=True, capture_output=True, text=True
        )
        lines = done.stdout.splitlines()
        tests = [line.split("::")[1] for line in lines if "::" in line]
        needed = ALWAYS.union(*(NEEDS[test] for test in tests))
        assert needed <= job.offers, job.name
        ran += tests
    assert sorted(ran) == sorted(NEEDS)
