"""The Git server for trials takes a token that is limited to one repository."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr


@dataclass(frozen=True)
class Remote:
    """A repository at the server that one test made, and what goes with it."""

    server: Any
    name: str
    # Another repository of the same user. The token is not for it.
    other: str
    token: SecretStr
    # The trial repository on this machine, with a branch that has one commit more.
    folder: Path

    def git(self, *arguments: str, folder: Path | None = None) -> Any:
        return self.server.git(folder or self.folder, *arguments, token=self.token)

    def push(self, repository: str, *branches: str) -> Any:
        return self.git("push", self.server.remote(repository), *branches)


@pytest.fixture
def remote(git_server: Any, trial_repository: Path) -> Iterator[Remote]:
    with git_server.new_repository() as name, git_server.new_repository() as other:
        token = git_server.new_token(name)
        yield _with_a_branch(Remote(git_server, name, other, token, trial_repository))


def _with_a_branch(made: Remote) -> Remote:
    (made.folder / "notes.txt").write_text("A note.\n", encoding="utf-8")
    author = ("-c", "user.name=Trial", "-c", "user.email=trial@example.org")
    for step in (
        ("switch", "--create", "add-a-note"),
        ("add", "notes.txt"),
        (*author, "commit", "--message=Add a note"),
    ):
        assert made.git(*step).returncode == 0
    return made


def test_a_branch_that_is_pushed_reaches_a_second_clone(
    remote: Remote, tmp_path: Path
) -> None:
    assert remote.push(remote.name, "main", "add-a-note").returncode == 0
    clone = tmp_path / "clone"
    address = remote.server.remote(remote.name)
    options = ("--branch", "main", "--single-branch")
    assert (
        remote.git("clone", *options, address, str(clone), folder=tmp_path).returncode
        == 0
    )
    assert not (clone / "notes.txt").exists()
    fetched = remote.git("fetch", "origin", "add-a-note", folder=clone)
    assert fetched.returncode == 0
    commits = [
        remote.git("rev-parse", name, folder=folder).stdout
        for name, folder in (("FETCH_HEAD", clone), ("add-a-note", remote.folder))
    ]
    assert commits[0] == commits[1]


def test_a_token_is_refused_at_another_repository(remote: Remote) -> None:
    pushed = remote.push(remote.other, "add-a-note")
    assert pushed.returncode != 0
    assert "403" in pushed.stderr
    read = remote.git("ls-remote", remote.server.remote(remote.other))
    assert read.returncode != 0
    assert "403" in read.stderr
    # Nothing arrived there. The API gives null for the branches of an empty one.
    branches = f"/repos/{remote.server.user}/{remote.other}/branches"
    assert not remote.server.get("GET", branches)


def test_a_request_to_merge_is_opened_and_read(remote: Remote) -> None:
    assert remote.push(remote.name, "main").returncode == 0
    assert remote.push(remote.name, "add-a-note").returncode == 0
    for branch in ("main", "add-a-note"):
        remote.server.wait_for_branch(remote.name, branch)
    path = f"/repos/{remote.server.user}/{remote.name}/pulls"
    wanted = {"title": "Add a note", "head": "add-a-note", "base": "main"}
    opened = remote.server.get("POST", path, wanted, token=remote.token)
    read = remote.server.get("GET", f"{path}/{opened['number']}", token=remote.token)
    assert (read["title"], read["state"]) == ("Add a note", "open")
    assert (read["head"]["ref"], read["base"]["ref"]) == ("add-a-note", "main")


def test_a_branch_that_does_not_come_is_named(remote: Remote) -> None:
    with pytest.raises(pytest.fail.Exception) as failed:
        remote.server.wait_for_branch(remote.name, "never-pushed", seconds=0.2)
    assert "never-pushed" in str(failed.value)


def test_the_set_up_leaves_the_trial_repository_and_a_token(
    git_server: Any, tmp_path: Path
) -> None:
    address = git_server.remote(git_server.repository)
    read = git_server.git(tmp_path, "ls-remote", address, token=git_server.token)
    assert read.returncode == 0
    assert "refs/heads/main" in read.stdout


def test_no_message_about_the_server_shows_a_secret(git_server: Any) -> None:
    path = "/repos/nobody/nothing"
    with pytest.raises(pytest.fail.Exception) as failed:
        git_server.get("GET", path)
    assert str(failed.value) == f"GET {path} gave 404."
    # No secret goes into the text of this test either, should it fail.
    shown = f"{git_server!r} {failed.value!r}"
    secrets = (git_server.password, git_server.token)
    assert not any(one.get_secret_value() in shown for one in secrets)


def test_a_repository_is_gone_when_its_test_has_ended(git_server: Any) -> None:
    def status(name: str) -> int:
        answer = git_server.ask("GET", f"/repos/{git_server.user}/{name}")
        return int(answer.status_code)

    def fails() -> None:
        raise RuntimeError("A test fails.")

    with git_server.new_repository() as stays:
        with (
            pytest.raises(RuntimeError, match=r"A test fails\."),
            git_server.new_repository() as name,
        ):
            assert status(name) == 200
            fails()
        assert (status(name), status(stays)) == (404, 200)
