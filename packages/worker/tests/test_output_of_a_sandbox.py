"""The worker reads what comes out of a sandbox up to a limit and no further."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from benethos_officina_worker.shared import containers, runtime
from benethos_officina_worker.shared.containers import Box, ContainerError, Containers

MANY = "import sys\nfor _ in range(400): sys.stdout.buffer.write(b'x' * 1_000_000)"
BACK = "import sys\nsys.stdout.buffer.write(sys.stdin.buffer.read())"
Stands = Callable[[str], list[list[str]]]


@pytest.fixture
def docker(monkeypatch: pytest.MonkeyPatch) -> Stands:
    """Let a program of the test stand in for Docker. Return what it was called with."""
    called: list[list[str]] = []

    def stands(program: str) -> list[list[str]]:
        begin = subprocess.Popen

        def started(words: list[str], **settings: Any) -> Any:
            called.append(words)
            settings.pop("env")
            return begin([sys.executable, "-c", program], **settings)

        monkeypatch.setattr(runtime.subprocess, "Popen", started)
        monkeypatch.setattr(Containers, "start", lambda *_: None)
        return called

    return stands


def _box(tmp_path: Path) -> Box:
    return Box("officina-made-up", tmp_path)


def test_an_output_without_an_end_is_not_kept_in_memory(
    docker: Stands, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker(MANY)
    read: list[int] = []
    run = containers.run_program

    def counted(words: Any, target: Any, *rest: Any, **more: Any) -> int:
        try:
            return run(words, target, *rest, **more)
        finally:
            read.append(target.tell())

    monkeypatch.setattr(containers, "run_program", counted)
    with pytest.raises(ContainerError, match="wrote too much"):
        Containers("no-image").run(_box(tmp_path), "git", "status")
    assert read[0] <= 50_000_001


def test_an_output_without_an_end_does_not_fill_the_disk(
    docker: Stands, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker(MANY)
    monkeypatch.setattr(containers, "_MOST_PACKED", 3_000_000)
    target = tmp_path / "work.bundle"
    with pytest.raises(ContainerError, match="wrote too much"):
        Containers("no-image").run(_box(tmp_path), "git", "bundle", target=target)
    assert target.stat().st_size <= 3_000_001


def test_a_secret_goes_over_the_input_and_stands_in_no_argument(
    docker: Stands, tmp_path: Path
) -> None:
    called = docker(BACK)
    said = Containers("no-image").run(_box(tmp_path), "cat", given=b"made up")
    assert said == "made up"
    assert "made up" not in " ".join(called[0])


def test_a_program_that_reads_nothing_of_its_input_ends(
    docker: Stands, tmp_path: Path
) -> None:
    docker("raise SystemExit(3)")
    with pytest.raises(ContainerError, match="cat ended with 3"):
        Containers("no-image").run(_box(tmp_path), "cat", given=b"x" * 10_000_000)


def test_a_file_goes_in_and_another_one_comes_out(
    docker: Stands, tmp_path: Path
) -> None:
    docker(BACK)
    source, target = tmp_path / "in.bin", tmp_path / "out.bin"
    source.write_bytes(bytes(range(256)) * 9000)
    said = Containers("no-image").run(
        _box(tmp_path), "dd", source=source, target=target
    )
    assert said == ""
    assert target.read_bytes() == source.read_bytes()
