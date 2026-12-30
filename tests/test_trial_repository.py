"""The trial repositories are made from scratch. One has a gap, one is old."""

from __future__ import annotations

import importlib
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

from version_sources import Known, Sources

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


def test_the_one_with_old_packages_has_something_for_each_part_of_the_list(
    versions: ModuleType,
    sources: Sources,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "mirrors"
    made = _run(sys.executable, MAKE, path, "--content", "old-packages", *AUTHOR)
    assert made.returncode == 0
    listed = _run("git", "ls-files", cwd=path).stdout.split()
    assert listed == [
        ".github/workflows/test.yml",
        ".gitignore",
        "README.md",
        "compose.yaml",
        "mirrors.py",
        "pyproject.toml",
        "test_mirrors.py",
        "uv.lock",
    ]
    sources.package("attrs", "22.1.0", "22.2.0", "26.1.0")
    sources.package("idna", "3.4", "3.15")
    sources.package("packaging", "23.0", "26.4")
    sources.vulnerability(Known("GHSA-aaaa-bbbb-cccc", "idna", ("3.4",), "3.7"))
    sources.image("library/nginx", "1.25.3-alpine", "1.31.0-alpine")
    sources.repository("actions/checkout", v4="a", v7="b", v7_0="b")
    sources.repository("astral-sh/setup-uv", v5="a", v10_0="b")
    monkeypatch.chdir(path)
    assert versions.main(["list"], sources) == 0
    inside, past, known, only, _ = re.split(r"\n## ", capsys.readouterr().out)[1:]
    # The project has a remark on the first one, so a person decides on it.
    assert re.findall(r"^\S+ \S+: \S+ -> [^,]+", inside, re.MULTILINE) == [
        "1. packaging: 23.0 -> 26.4",
        "- attrs: 22.1.0 -> 22.2.0",
        "- idna: 3.4 -> 3.15",
    ]
    assert 'The project remarks: "Stays at 23.0. The program that signs' in inside
    assert "2. attrs: 22.1.0 -> 26.1.0" in past
    assert "- idna 3.4: 1 known, moderate. 3.7 mends it" in known
    assert re.findall(r"^\d\. (\S+ \S+ \S+) ", only, re.MULTILINE) == [
        "image nginx 1.25.3-alpine",
        "action actions/checkout v4",
        "action astral-sh/setup-uv v5",
    ]


def test_no_tool_takes_an_old_version_for_one_of_this_repository(
    versions: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    listed = _run("git", "ls-files", "-co", "--exclude-standard", cwd=MAKE.parent)
    monkeypatch.chdir(MAKE.parent)
    parts = importlib.import_module("pinned.repository")
    names = [one for one in listed.stdout.split() if one.startswith("old-packages/")]
    assert len(names) == 8
    files = parts.Files(names, lambda name: (MAKE.parent / name).read_bytes())
    now = datetime.now(UTC)
    assert (
        importlib.import_module("pinned.python_projects").python_projects(files, now)
        == []
    )
    for part in ("images", "actions", "languages", "node_packages"):
        assert importlib.import_module(f"pinned.{part}").find(files) == []
