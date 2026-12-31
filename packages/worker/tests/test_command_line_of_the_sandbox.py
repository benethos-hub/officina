"""Every container gets the limits of the sandbox. No Docker is needed here."""

from __future__ import annotations

import io
import subprocess
from pathlib import Path
from typing import Any

import pytest

from benethos_officina_worker.shared import containers, runtime
from benethos_officina_worker.shared.containers import Box, Containers

# Each of these stands in front of the name of the image.
LIMITS = {
    "--cap-drop": "ALL",
    "--security-opt": "no-new-privileges",
    "--memory": "1g",
    "--memory-swap": "1g",
    "--pids-limit": "256",
    "--pull": "never",
    "--user": "1000:1000",
}


class Docker:
    """Stands for the program ``docker`` and keeps what it was called with."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        # Only names. A test that fails prints what it compares.
        self.variables_of_the_worker: set[str] = set()

    def note(self, words: list[str], env: dict[str, str]) -> None:
        program, *arguments = words
        assert program == "docker"
        self.calls.append(arguments)
        self.variables_of_the_worker |= {
            name for name in env if name.startswith("OFFICINA_")
        }

    def run(
        self, words: list[str], *, env: dict[str, str], **_: Any
    ) -> subprocess.CompletedProcess[str]:
        self.note(words, env)
        if words[1:3] == ["container", "inspect"]:
            return subprocess.CompletedProcess(words, 1, "", "No such container")
        return subprocess.CompletedProcess(words, 0, "", "")

    @property
    def started(self) -> list[str]:
        """The words of the one call that started a container."""
        (words,) = [one for one in self.calls if one[0] == "run"]
        return words


@pytest.fixture
def docker(monkeypatch: pytest.MonkeyPatch) -> Docker:
    docker = Docker()

    class Program:
        returncode = 0

        def __init__(self, words: list[str], *, env: dict[str, str], **_: Any) -> None:
            docker.note(words, env)
            self.stdout = io.BytesIO(b"an answer")

        def __enter__(self) -> Program:
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def kill(self) -> None:
            raise AssertionError

    monkeypatch.setattr(runtime.subprocess, "run", docker.run)
    monkeypatch.setattr(runtime.subprocess, "Popen", Program)
    # Windows has no number for a user.
    monkeypatch.setattr(containers, "_user", lambda: "1000:1000")
    monkeypatch.setenv("OFFICINA_WORKER_NATS_PASSWORD", "private")
    return docker


def _start(folder: Path, *, network: bool) -> None:
    Containers("image").start(Box("officina-a", folder, network))


@pytest.mark.parametrize(
    ("way", "network"),
    [
        ("command", "none"),
        ("command with a network", "officina-a-network"),
        ("ask", "none"),
        ("ask_about", "none"),
        ("fetch", "a network of its own"),
    ],
)
def test_a_container_starts_with_every_limit(
    way: str, network: str, docker: Docker, tmp_path: Path
) -> None:
    sandboxes = Containers("image")
    match way:
        case "command":
            _start(tmp_path, network=False)
        case "command with a network":
            _start(tmp_path, network=True)
        case "ask":
            sandboxes.ask("image", "program")
        case "ask_about":
            assert sandboxes.ask_about(b"content", "program") == (0, b"an answer")
        case "fetch":
            sandboxes.fetch(io.BytesIO(), 100, 5.0, "program")
    words = docker.started
    options = words[: words.index("image")]
    given = {name: options[options.index(name) + 1] for name in LIMITS}
    assert given == LIMITS
    assert "--read-only" in options
    assert "--privileged" not in options
    connected = options[options.index("--network") + 1]
    if way == "fetch":
        assert connected == options[options.index("--name") + 1]
        assert connected.startswith("officina-")
    else:
        assert connected == network
    # A folder of the machine is seen by the commands of an agent alone.
    assert options.count("--mount") == (1 if way.startswith("command") else 0)
    assert not {"--volume", "-v"} & set(options)


def test_docker_gets_no_setting_of_the_worker(docker: Docker, tmp_path: Path) -> None:
    sandboxes = Containers("image")
    _start(tmp_path, network=True)
    sandboxes.ask("image", "program")
    sandboxes.ask_about(b"content", "program")
    sandboxes.fetch(io.BytesIO(), 100, 5.0, "program")
    assert len(docker.calls) > 4
    assert docker.variables_of_the_worker == set()
