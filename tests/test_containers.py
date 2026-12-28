"""The Compose files keep to the rules, and the servers of the tests answer."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

import psycopg
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTAINERS = ROOT / "containers"
COMPOSE_FILES = sorted(CONTAINERS.rglob("compose*.y*ml"))

# A tag that begins with at least two numbers, such as 19.0-trixie.
VERSIONED = re.compile(r"[^:]+(:\d+)?[^:]*:\d+\.\d+[\w.-]*(@sha256:[0-9a-f]{64})?")

each_compose_file = pytest.mark.parametrize(
    "file", COMPOSE_FILES, ids=lambda path: path.relative_to(ROOT).as_posix()
)


def _services(file: Path) -> dict[str, dict[str, Any]]:
    services = yaml.safe_load(file.read_text(encoding="utf-8"))["services"]
    assert isinstance(services, dict)
    return services


def _is_on_loopback(port: Any) -> bool:
    if isinstance(port, dict):
        return port.get("host_ip") == "127.0.0.1"
    return str(port).startswith("127.0.0.1:")


def test_there_are_compose_files_to_check() -> None:
    assert COMPOSE_FILES


@each_compose_file
def test_every_port_is_on_the_loopback_address(file: Path) -> None:
    for name, service in _services(file).items():
        assert service.get("network_mode") != "host", name
        for port in service.get("ports", []):
            assert _is_on_loopback(port), f"{name}: {port}"


@each_compose_file
def test_every_image_carries_a_version(file: Path) -> None:
    for name, service in _services(file).items():
        assert VERSIONED.fullmatch(service["image"]), f"{name}: {service['image']}"


@each_compose_file
def test_git_ignores_the_secrets(file: Path) -> None:
    secret = file.parent / "secrets" / "password"
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", str(secret)], cwd=ROOT, check=False
    )
    assert ignored.returncode == 0


def test_the_database_server_answers(postgres_url: str) -> None:
    with psycopg.connect(postgres_url) as connection:
        assert connection.info.server_version >= 190000
        row = connection.execute("SELECT current_database()").fetchone()
    assert row is not None
    assert row[0].startswith("tests_")
