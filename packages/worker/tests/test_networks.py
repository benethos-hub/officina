"""The worker starts its sandboxes, and none of their networks stays behind."""

from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_worker.shared import containers as making
from benethos_officina_worker.shared import networks
from benethos_officina_worker.shared.containers import Box, ContainerError, Containers

NAME = "officina-0123456789abcdef-network"


class Docker:
    """Takes the calls of Docker and answers those that begin with certain words."""

    def __init__(self, **said: str) -> None:
        # What Docker says of an error, by the second word of a call.
        self.said = said
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *words: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(words)
        said = self.said.get(words[1], "")
        return subprocess.CompletedProcess(words, 1 if said else 0, "", said)


@pytest.fixture
def docker(monkeypatch: pytest.MonkeyPatch) -> Docker:
    docker = Docker()
    monkeypatch.setattr(networks, "docker", docker)
    monkeypatch.setattr(making, "docker", docker)
    monkeypatch.setattr(networks.time, "sleep", lambda _: None)
    return docker


def test_a_network_is_small_and_can_be_found_again(docker: Docker) -> None:
    networks.make_network(NAME)
    [words] = docker.calls
    assert words[:4] == ("network", "create", "--label", "officina=sandbox")
    assert "0.0.0.0/28" in words
    assert "com.docker.network.bridge.name=offs-0123456789" in words
    assert words[-1] == NAME


def test_a_network_that_is_there_is_taken(docker: Docker) -> None:
    docker.said["create"] = f"network with name {NAME} already exists"
    networks.make_network(NAME)
    assert len(docker.calls) == 1


def test_an_older_docker_gives_a_large_network(docker: Docker) -> None:
    docker.said["create"] = "invalid subnet"
    with pytest.raises(ContainerError, match="No network could be made"):
        networks.make_network(NAME)
    assert ["--subnet" in words for words in docker.calls] == [True, False]


def test_a_network_that_stays_is_named_in_the_log(
    docker: Docker, caplog: pytest.LogCaptureFixture
) -> None:
    docker.said["rm"] = f"network {NAME} has active endpoints"
    networks.remove_network(NAME)
    assert len(docker.calls) > 1
    assert f"The network {NAME} is left over." in caplog.text
    docker.said["rm"] = f"network {NAME} not found"
    docker.calls.clear()
    networks.remove_network(NAME)
    assert len(docker.calls) == 1


def test_the_network_goes_when_the_container_of_a_fetch_cannot_be_removed(
    docker: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*words: str) -> subprocess.CompletedProcess[str]:
        if words[0] == "rm":
            raise ContainerError("Docker did not answer.")
        return docker(*words)

    monkeypatch.setattr(making, "docker", fails)
    monkeypatch.setattr(making, "run_program", lambda *_: 0)
    monkeypatch.setattr(making, "_alone", lambda *_: ())
    with pytest.raises(ContainerError, match="did not answer"):
        Containers("image").fetch(BytesIO(), 1, 1.0, "true")
    assert [words[:2] for words in docker.calls] == [
        ("network", "create"),
        ("network", "rm"),
    ]


def test_a_worker_that_starts_removes_what_lost_ones_left(docker: Docker) -> None:
    networks.remove_old_networks()
    [words] = docker.calls
    assert words[:3] == ("network", "prune", "--force")
    assert {"label=officina=sandbox", "until=1h"} <= set(words)


def test_a_container_that_was_never_started_makes_room(
    docker: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    removed = ("rm", "--force", "officina-box")

    def state_of(_: str) -> str:
        return "running" if removed in docker.calls else "created"

    monkeypatch.setattr(making, "state_of", state_of)
    monkeypatch.setattr(making.time, "sleep", lambda _: None)
    Containers("image").start(Box("officina-box", Path()))
    assert docker.calls == [removed]


@pytest.fixture
def boxes(sandbox_image: str, tmp_path: Path) -> Iterator[list[Box]]:
    boxes = [
        Box(f"officina-{uuid4().hex}", tmp_path, network=True, begins="")
        for _ in range(40)
    ]
    yield boxes
    with ThreadPoolExecutor() as pool:
        list(pool.map(Containers(sandbox_image).remove, [box.name for box in boxes]))


async def test_forty_sandboxes_have_a_network_side_by_side(
    boxes: list[Box], sandbox_image: str
) -> None:
    containers = Containers(sandbox_image)
    ran = await asyncio.gather(*(containers.command(box, "true", 60) for box in boxes))
    assert {one.code for one in ran} == {0}
