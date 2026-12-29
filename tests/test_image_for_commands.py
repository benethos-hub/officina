"""The image for commands holds what the tests of a small project need."""

from __future__ import annotations

import subprocess
from pathlib import Path
from uuid import uuid4

import pytest


def _run(image: str, folder: Path, *command: str) -> subprocess.CompletedProcess[str]:
    """Run a command in a container without a network and remove the container."""
    name = f"agent-xt-command-{uuid4().hex}"
    # Docker would look for a missing image in a public registry.
    options = ("--pull", "never", "--rm", "--name", name, "--network", "none")
    # The user of the image is another one than that of the folder.
    mount = f"type=bind,source={folder},target=/copy,readonly"
    try:
        return subprocess.run(
            ["docker", "run", *options, "--mount", mount, "--workdir", "/copy"]
            + ["--read-only", "--cap-drop", "ALL", image, *command],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    finally:
        subprocess.run(
            ["docker", "rm", "--force", name], capture_output=True, check=False
        )


def test_the_tests_of_the_trial_repository_run_without_a_network(
    image_for_commands: str, trial_repository: Path
) -> None:
    result = _run(
        image_for_commands, trial_repository, "python", "-B", "-m", "unittest"
    )
    assert result.returncode == 1
    assert "Ran 6 tests" in result.stderr
    assert "FAILED (errors=1)" in result.stderr


@pytest.mark.parametrize("tool", ["git", "python", "uv"])
def test_the_tools_are_there(
    tool: str, image_for_commands: str, tmp_path: Path
) -> None:
    result = _run(image_for_commands, tmp_path, tool, "--version")
    assert result.returncode == 0, result.stderr


def test_the_image_does_not_run_as_root(
    image_for_commands: str, tmp_path: Path
) -> None:
    assert _run(image_for_commands, tmp_path, "id", "-u").stdout.strip() != "0"
