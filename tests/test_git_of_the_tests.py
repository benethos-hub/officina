"""No Git that the tests start goes on in the background after its command."""

from __future__ import annotations

import runpy
import subprocess
from pathlib import Path

import pytest

from test_pre_commit import Yard
from version_sources import Repository

MAKE = Path(__file__).resolve().parent.parent / "trial-repository" / "make.py"
AUTHOR = ("-c", "user.name=Trial", "-c", "user.email=trial@example.org")
QUESTION = ("config", "--get", "maintenance.auto")


def test_no_command_starts_a_maintenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def git(*arguments: str) -> None:
        subprocess.run(["git", *AUTHOR, *arguments], cwd=tmp_path, check=True)

    git("init", "--quiet", "--initial-branch=main")
    git("init", "--quiet", "--bare", "remote.git")
    trace = tmp_path / "trace"
    monkeypatch.setenv("GIT_TRACE", str(trace))
    git("commit", "--quiet", "--allow-empty", "--message=Work")
    # The Git that takes a push drops most variables of the one that pushes.
    git("push", "--quiet", "./remote.git", "main")
    git("fetch", "--quiet", "./remote.git", "main")
    told = trace.read_text(encoding="utf-8")
    assert "receive-pack" in told
    assert "maintenance" not in told


def test_a_git_with_settings_of_its_own_starts_none_either(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    for name in ("hooks", "versions"):
        (tmp_path / name).mkdir()
    assert Yard(tmp_path / "hooks").git(*QUESTION) == "false\n"
    assert Repository(tmp_path / "versions").git(*QUESTION) == "false\n"
    runpy.run_path(str(MAKE))["_git"](tmp_path, *QUESTION)
    assert capfd.readouterr().out == "false\n"
