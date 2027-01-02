"""The workflows read every Dockerfile with a lint and build every image."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
LINT = "benethos-hub/.github/.github/workflows/dockerfile-lint.yml@main"


def _jobs(file: str) -> dict[str, dict[str, Any]]:
    text = (ROOT / ".github/workflows" / file).read_text(encoding="utf-8")
    jobs = yaml.safe_load(text)["jobs"]
    assert isinstance(jobs, dict)
    return jobs


def _dockerfiles() -> list[str]:
    """Every Dockerfile of the repository, also one that is not committed yet."""
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    done = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
    found = [
        name
        for name in done.stdout.split("\0")
        if Path(name).name.startswith(("Dockerfile", "Containerfile"))
    ]
    assert found
    return found


def test_the_lint_is_the_one_of_the_organisation() -> None:
    job = _jobs("ci.yml")["dockerfile-lint"]
    assert job["uses"] == LINT
    assert job["permissions"] == {"contents": "read", "security-events": "write"}


def test_the_lint_reads_every_dockerfile() -> None:
    patterns = _jobs("ci.yml")["dockerfile-lint"]["with"]["files"].split()
    # The shared workflow finds the files in the same way.
    read = {
        path.relative_to(ROOT).as_posix()
        for pattern in patterns
        for path in ROOT.glob(pattern)
    }
    assert set(_dockerfiles()) <= read


def test_the_lint_trusts_each_registry_that_an_image_comes_from() -> None:
    inputs = _jobs("ci.yml")["dockerfile-lint"]["with"]
    trusted = set(inputs["trusted-registries"].split())
    for name in _dockerfiles():
        stages: set[str] = set()
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            words = line.split()
            if not words or words[0] != "FROM":
                continue
            if words[1] not in stages:
                # A first part with a dot is a registry. Without one it is Docker Hub.
                first, slash, _ = words[1].partition("/")
                registry = first if slash and "." in first else "docker.io"
                assert registry in trusted, f"{name}: {words[1]}"
            stages.update(words[3:4])


def test_a_workflow_builds_every_image() -> None:
    steps = [
        step
        for file in ("ci.yml", "after-merge.yml")
        for job in _jobs(file).values()
        for step in job.get("steps", ())
    ]
    commands = {line for step in steps for line in step.get("run", "").splitlines()}
    built = {step.get("with", {}).get("file") for step in steps}
    for name in _dockerfiles():
        script = f"sh {Path(name).with_name('build.sh').as_posix()}"
        assert name in built or script in commands, name
