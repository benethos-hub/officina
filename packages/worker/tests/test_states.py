"""A person chooses a branch, a tag or a commit of a repository to take along."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4
from zipfile import ZipFile

import pytest

from benethos_officina_common.messaging.packs import (
    MAX_STATES,
    NamedState,
    SavePackPart,
    TellStates,
    WantedState,
)
from benethos_officina_common.messaging.turns import PackRepository, Remote, Source
from benethos_officina_worker.copies import remotes
from benethos_officina_worker.copies.branches import clone, unpack
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.git import OnMachine
from benethos_officina_worker.copies.remotes import fetch, place_of, tags_of
from benethos_officina_worker.copies.repositories import (
    NoSuchStateError,
    Repositories,
    Start,
)
from benethos_officina_worker.shared.signing_in import SignIn
from benethos_officina_worker.turns.packing import pack_repository
from given_messages import given
from running_git import run_git

CommitFile = Callable[[Path, str, str], str]
WHO = ("-c", "user.name=Ada", "-c", "user.email=ada@example.org")


def _source(**fields: Any) -> Source:
    empty = dict.fromkeys(("branch", "commit", "thread_branch", "remote"))
    return given(Source, **{"repository": "parking"} | empty | fields)


@pytest.fixture
def folder(trial_repository: Path, tmp_path: Path) -> Path:
    """The repository of a project below the folder of the worker."""
    folder = tmp_path / "repositories" / "parking"
    shutil.copytree(trial_repository, folder)
    return folder


@pytest.fixture
def copies(folder: Path) -> Copies:
    return Copies(Repositories(folder.parent), None)


def _branch(folder: Path, name: str, commit: str) -> None:
    run_git(folder, "branch", name, commit)


def _commit_of_year(folder: Path, year: int) -> str:
    """Make a commit of a year beside all branches, and return it."""
    tree = run_git(folder, "rev-parse", "HEAD^{tree}")
    entry = f"tree {tree}\nauthor Ada <ada@example.org> 0 +0000\n"
    seconds = (year - 1970) * 31_557_600
    entry += f"committer Ada <ada@example.org> {seconds} +0000\n\nOf {year}\n"
    file = folder.parent / "commit"
    file.write_bytes(entry.encode())
    return run_git(folder, "hash-object", "-t", "commit", "-w", str(file))


def _chosen(copies: Copies, kind: Any, name: str, **fields: Any) -> Start:
    return copies.chosen(_source(**fields), WantedState(kind=kind, name=name))[1]


def test_the_branches_and_the_tags_are_named_the_newest_first(
    copies: Copies, folder: Path
) -> None:
    run_git(folder, "branch", "--move", "main")
    old, middle, new = (_commit_of_year(folder, year) for year in (2031, 2032, 2033))
    _branch(folder, "release/one", old)
    _branch(folder, "next", middle)
    # Agents work on it. It comes last, although it is the newest.
    _branch(folder, "officina/12345678/87654321", new)
    run_git(folder, "tag", "light", old)
    run_git(folder, *WHO, "tag", "--message", "The first", "with-a-text", middle)
    run_git(folder, "tag", "of-a-file", f"{middle}:README.md")
    states = copies.states(_source())
    main = run_git(folder, "rev-parse", "main")
    assert [(one.name, one.commit) for one in states.branches] == [
        ("next", middle),
        ("release/one", old),
        ("main", main),
        ("officina/12345678/87654321", new),
    ]
    # A tag with a text of its own names its commit too, and one of a file names none.
    assert set(states.tags) == {
        NamedState(name="light", commit=old),
        NamedState(name="with-a-text", commit=middle),
    }
    assert (states.more_branches, states.more_tags) == (0, 0)


def test_of_many_the_first_are_named(copies: Copies, folder: Path) -> None:
    head = run_git(folder, "rev-parse", "HEAD")
    branches = len(run_git(folder, "branch", "--list").splitlines())
    lines = [f"create refs/tags/v{number} {head}" for number in range(MAX_STATES + 3)]
    lines += [f"create refs/heads/{'long/' * 51}{number} {head}" for number in range(2)]
    packed = folder / ".git" / "packed-refs"
    with packed.open("a", encoding="utf-8", newline="\n") as file:
        file.writelines(f"{head} {line.split()[1]}\n" for line in lines)
    states = copies.states(_source())
    assert (len(states.tags), states.more_tags) == (MAX_STATES, 3)
    # No message takes a name that is so long.
    assert (len(states.branches), states.more_branches) == (branches, 2)


def test_a_person_chooses_a_state(
    copies: Copies, folder: Path, commit_file: CommitFile
) -> None:
    first = run_git(folder, "rev-parse", "HEAD")
    run_git(folder, *WHO, "tag", "--message", "The first", "v1")
    second = commit_file(folder, "new.txt", "new")
    _branch(folder, "release/two", second)
    # A tag can have the name of a branch, and a branch one that looks like a hash.
    run_git(folder, "tag", "release/two", first)
    _branch(folder, first[:10], second)
    assert _chosen(copies, "branch", "release/two") == Start("release/two", second)
    assert _chosen(copies, "tag", "release/two") == Start(None, first)
    assert _chosen(copies, "tag", "v1") == Start(None, first)
    for name in (first, first[:7], first[:10]):
        assert _chosen(copies, "commit", name) == Start(None, first)


@pytest.mark.parametrize(
    ("kind", "name"),
    [
        ("branch", "gone"),
        ("tag", "main"),
        # Only the whole name counts, and nothing of it is a pattern or an option.
        ("branch", "release"),
        ("branch", "mai*"),
        ("branch", "main^{commit}"),
        ("tag", "--all"),
        ("branch", "../tags/v1"),
        ("commit", "0" * 40),
        ("commit", "0" * 64),
    ],
)
def test_what_is_not_there_is_no_state(
    kind: Any, name: str, copies: Copies, folder: Path
) -> None:
    run_git(folder, "branch", "--move", "main")
    run_git(folder, "tag", "v1")
    _branch(folder, "release/two", "HEAD")
    with pytest.raises(NoSuchStateError):
        _chosen(copies, kind, name)


def test_a_hash_names_a_commit_alone(
    copies: Copies, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for what in ("HEAD^{tree}", "HEAD:README.md"):
        with pytest.raises(NoSuchStateError):
            _chosen(copies, "commit", run_git(folder, "rev-parse", what))
    # One that begins two commits names none.
    head = run_git(folder, "rev-parse", "HEAD")
    other = _commit_of_year(folder, 2031)
    asked = OnMachine.git

    def two(self: OnMachine, *words: str, **fields: Any) -> str:
        if words[-1].startswith("--disambiguate="):
            return f"{head}\n{other}"
        return asked(self, *words, **fields)

    monkeypatch.setattr(OnMachine, "git", two)
    with pytest.raises(NoSuchStateError):
        _chosen(copies, "commit", head[:7])


async def test_the_state_that_was_chosen_is_packed(
    copies: Copies, folder: Path, commit_file: CommitFile
) -> None:
    first = run_git(folder, "rev-parse", "HEAD")
    run_git(folder, "tag", "v1")
    commit_file(folder, "new.txt", "new")
    told: list[Any] = []

    async def tell(request: Any) -> bool:
        told.append(request)
        return True

    wanted = WantedState(kind="tag", name="v1")
    task = PackRepository(
        id=uuid4(), source=_source(), wanted=wanted, most_bytes=200_000_000
    )
    assert await pack_repository(copies, task, 1, tell)
    states, part = told[1:]
    assert isinstance(states, TellStates)
    assert states.states == copies.states(_source())
    assert isinstance(part, SavePackPart)
    assert (part.commit, part.branch) == (first, None)
    with ZipFile(BytesIO(part.content)) as archive:
        assert "new.txt" not in archive.namelist()


class TestOfARemote:
    """What can be chosen of a project with a remote is what was fetched last."""

    @pytest.fixture
    def remote(self, folder: Path, git_remote: Any) -> Remote:
        run_git(folder, "branch", "--move", "main")
        git_remote.take(folder, "main")
        return Remote(address=git_remote.address, branch="main")

    @pytest.fixture
    def sign_in(self, git_remote: Any) -> SignIn:
        return SignIn(git_remote.address, git_remote.credential)

    def test_it_names_what_the_remote_had(
        self,
        copies: Copies,
        folder: Path,
        git_remote: Any,
        remote: Remote,
        sign_in: SignIn,
    ) -> None:
        first = git_remote.git("rev-parse", "main")
        git_remote.git("tag", "v1", "main")
        git_remote.git(*WHO, "tag", "--message", "Two", "v2", "main")
        # These belong to the folder and not to the remote.
        _branch(folder, "of-the-folder", "main")
        run_git(folder, "tag", "of-the-folder")
        source = _source(remote=remote)
        before = copies.states(source)
        assert (before.branches, before.tags) == ((), ())
        assert fetch(folder, remote, sign_in) is not None
        states = copies.states(source)
        assert [one.name for one in states.branches] == ["main"]
        assert {one.name: one.commit for one in states.tags} == {
            "v1": first,
            "v2": first,
        }
        for kind in ("branch", "tag"):
            with pytest.raises(NoSuchStateError):
                _chosen(copies, kind, "of-the-folder", remote=remote)
        assert _chosen(copies, "tag", "v1", remote=remote) == Start(None, first)

    def test_a_tag_that_moved_or_went_stops_no_fetch(
        self,
        copies: Copies,
        folder: Path,
        git_remote: Any,
        remote: Remote,
        sign_in: SignIn,
        commit_file: CommitFile,
    ) -> None:
        older = git_remote.git("rev-parse", "main")
        newer = commit_file(folder, "new.txt", "new")
        git_remote.take(folder, "main")
        for name in ("moves", "goes"):
            git_remote.git("tag", name, "main")
        fetch(folder, remote, sign_in)
        # Git follows a tag that moves forward by itself, and this one moves back.
        git_remote.git("tag", "--force", "moves", older)
        git_remote.git("tag", "--delete", "goes")
        found = fetch(folder, remote, sign_in)
        assert found is not None
        assert found.commit == newer
        assert copies.states(_source(remote=remote)).tags == (
            NamedState(name="moves", commit=older),
        )

    def test_a_run_begins_without_the_tags_when_they_do_not_come(
        self,
        folder: Path,
        git_remote: Any,
        remote: Remote,
        sign_in: SignIn,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        git_remote.git("tag", "v1", "main")
        place = folder / ".git" / tags_of(remote.address)
        place.mkdir(parents=True)
        # What another worker holds at the moment.
        (place / "v1.lock").touch()
        assert fetch(folder, remote, sign_in) is not None
        (place / "v1.lock").unlink()
        # Nor does it wait for them for long.
        monkeypatch.setattr(remotes, "_FOR_TAGS", 0.0)
        assert fetch(folder, remote, sign_in) is not None
        assert run_git(folder, "for-each-ref", tags_of(remote.address)) == ""

    def test_no_copy_of_an_agent_gets_them(
        self,
        folder: Path,
        git_remote: Any,
        remote: Remote,
        sign_in: SignIn,
        tmp_path: Path,
    ) -> None:
        git_remote.git("tag", "v1", "main")
        fetch(folder, remote, sign_in)
        assert run_git(folder, "for-each-ref", tags_of(remote.address)) != ""
        copy, below = tmp_path / "copy", tmp_path / "below"
        clone(folder, copy, "work", uuid4(), None, place_of(remote.address))
        unpack(OnMachine(copy), below, "part", uuid4())
        for one in (copy, below):
            names = run_git(one, "for-each-ref", "--format=%(refname)").splitlines()
            assert not [name for name in names if "tags" in name.split("/")]
