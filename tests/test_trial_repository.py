"""The trial repository is made from scratch and has its one gap."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

MAKE = Path(__file__).resolve().parent.parent / "trial-repository" / "make.py"
AUTHOR = ("--name", "Trial", "--address", "trial@example.org")


def _run(
    *command: str | Path, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)


def test_its_tests_fail_in_the_one_expected_place(trial_repository: Path) -> None:
    result = _run(sys.executable, "-B", "-m", "unittest", cwd=trial_repository)
    assert "Ran 6 tests" in result.stderr
    assert "FAILED (errors=1)" in result.stderr
    assert "ERROR: test_the_receipt_names_the_time_and_the_fee" in result.stderr
    assert "has no attribute 'receipt'" in result.stderr


def test_it_holds_one_commit_of_the_author_that_is_named(
    trial_repository: Path,
) -> None:
    log = _run(
        "git", "log", "--format=%an %ae %cn %ce", "main", "--", cwd=trial_repository
    )
    assert log.stdout == "Trial trial@example.org Trial trial@example.org\n"
    status = _run("git", "status", "--porcelain", cwd=trial_repository)
    assert status.stdout == ""


def test_no_configuration_of_the_machine_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "settings"
    settings.write_text("[commit]\n\tgpgSign = true\n[user]\n\tname = Someone\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Someone")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    path = tmp_path / "made"
    assert _run(sys.executable, MAKE, path, *AUTHOR).returncode == 0
    monkeypatch.delenv("GIT_DIR")
    assert _run("git", "log", "--format=%an", cwd=path).stdout == "Trial\n"


def test_two_of_them_lie_below_one_folder_and_differ_in_one_file(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "repositories"
    files = {}
    for name in ("parking", "garage"):
        assert _run(sys.executable, MAKE, folder, "--as", name, *AUTHOR).returncode == 0
        listed = _run("git", "ls-files", cwd=folder / name).stdout.split()
        files[name] = {one: (folder / name / one).read_bytes() for one in listed}
    parking, garage = files["parking"], files["garage"]
    assert parking.keys() == garage.keys()
    assert [one for one in parking if parking[one] != garage[one]] == ["README.md"]
    assert parking["README.md"].endswith(b"This is the repository `parking`.\n")
    again = _run(sys.executable, MAKE, folder, "--as", "garage", *AUTHOR)
    assert again.returncode == 2


@pytest.mark.parametrize("name", ["..", "a/b", "", "-a", "A b"])
def test_a_name_that_is_no_plain_word_is_refused(name: str, tmp_path: Path) -> None:
    result = _run(sys.executable, MAKE, tmp_path / "all", f"--as={name}", *AUTHOR)
    assert result.returncode == 2
    assert "small letters and digits" in result.stderr
    assert not (tmp_path / "all").exists()


@pytest.mark.parametrize("occupied", ["folder", "file"])
def test_a_path_that_is_in_use_is_refused(occupied: str, tmp_path: Path) -> None:
    path = tmp_path / "used"
    kept = path / "kept.txt" if occupied == "folder" else path
    kept.parent.mkdir(exist_ok=True)
    kept.write_text("words")
    result = _run(sys.executable, MAKE, path, *AUTHOR)
    assert result.returncode == 2
    assert "is not an empty folder" in result.stderr
    assert kept.read_text() == "words"
    assert os.listdir(kept.parent) == [kept.name]
