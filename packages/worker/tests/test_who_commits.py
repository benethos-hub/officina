"""A commit in a copy names the agent, also when a command gives another name."""

from __future__ import annotations

import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.copies import Copies
from given_copies import copies_of
from given_messages import given

RUN = uuid4()
SOMEBODY = ("-c", "user.name=Somebody", "-c", "user.email=somebody@example.org")
AUTHOR_AND_COMMITTER = "--format=%an <%ae>%n%cn <%ce>"


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True
    )
    return done.stdout.decode().strip()


def _commit(folder: Path, name: str, *settings: str) -> None:
    """Commit a new file as an agent does."""
    (folder / f"{name}.txt").write_text(name)
    _git(folder, "add", "--all")
    _git(folder, *settings, "commit", "--quiet", "--message", f"Add {name}")


def _names(folder: Path, commit: str = "HEAD") -> list[str]:
    """Return whom a commit is from and who made it."""
    return _git(folder, "log", "-1", AUTHOR_AND_COMMITTER, commit).splitlines()


def _agent(owner: UUID) -> str:
    return f"An agent of Officina <agent-{owner.hex[:8]}@example.org>"


@pytest.fixture(autouse=True)
def no_name_from_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take the variables away that the machine of the tests can have."""
    for who in ("AUTHOR", "COMMITTER"):
        for what in ("NAME", "EMAIL"):
            monkeypatch.delenv(f"GIT_{who}_{what}", raising=False)


@pytest.fixture
def copies(trial_repository: Path, tmp_path: Path) -> Copies:
    folder = tmp_path / "copies"
    folder.mkdir()
    return copies_of(trial_repository, folder)


def test_a_name_that_a_command_gives_does_not_count(copies: Copies) -> None:
    above = given(Workplace, owner=uuid4(), origin=None)
    below = given(Workplace, owner=uuid4(), origin=above.owner)
    for name, workplace in (("above", above), ("below", below)):
        agent = [_agent(workplace.owner)] * 2
        folder = copies.open(RUN, workplace, new=True).working_copy
        _commit(folder, name, *SOMEBODY)
        assert _names(folder) == agent
        # A merge is a commit too.
        _git(folder, "switch", "--quiet", "--create", "other", "HEAD~1")
        _commit(folder, f"beside-{name}", *SOMEBODY)
        _git(folder, "switch", "--quiet", "-")
        _git(folder, *SOMEBODY, "merge", "--quiet", "--no-edit", "other")
        assert _git(folder, "rev-parse", "HEAD^2") == _git(folder, "rev-parse", "other")
        assert _names(folder) == agent


def test_a_name_in_the_settings_of_the_copy_does_not_count(
    copies: Copies, trial_repository: Path
) -> None:
    workplace = given(Workplace, owner=uuid4(), origin=None)
    folder = copies.open(RUN, workplace, new=True).working_copy
    _git(folder, "config", "user.name", "Somebody")
    _git(folder, "config", "user.email", "somebody@example.org")
    _commit(folder, "one")
    assert _names(folder) == [_agent(workplace.owner)] * 2
    # The worker commits what the agent left.
    (folder / "two.txt").write_text("two")
    stored = copies.store(RUN, workplace)
    assert stored is not None
    assert _git(
        trial_repository, "show", "--format=", "--name-only", stored.branch
    ) == ("two.txt")
    assert _names(trial_repository, stored.branch) == [_agent(workplace.owner)] * 2


def test_an_agent_can_say_whom_a_change_is_from(copies: Copies) -> None:
    workplace = given(Workplace, owner=uuid4(), origin=None)
    folder = copies.open(RUN, workplace, new=True).working_copy
    (folder / "one.txt").write_text("one")
    _git(folder, "add", "--all")
    author = "--author=Somebody <somebody@example.org>"
    _git(folder, "commit", "--quiet", author, "--message", "Add one")
    assert _names(folder) == [
        "Somebody <somebody@example.org>",
        _agent(workplace.owner),
    ]


def test_another_repository_in_a_workplace_takes_any_name(copies: Copies) -> None:
    # The tests of a project can make one and look at the name.
    parts = copies.open(RUN, given(Workplace, owner=uuid4(), origin=None), new=True)
    folder = parts.working_copy.parent / "temp" / "made-by-a-test"
    folder.mkdir()
    _git(folder, "init", "--quiet")
    _commit(folder, "one", *SOMEBODY)
    assert _names(folder) == ["Somebody <somebody@example.org>"] * 2
