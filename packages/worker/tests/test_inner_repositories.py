"""A repository that lies inside of a copy keeps no file of an agent from the branch."""

from __future__ import annotations

import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.turns import Briefing, Source, Workplace
from benethos_officina_worker.copies import inner_repositories
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.below import move
from benethos_officina_worker.turns.known import Known
from benethos_officina_worker.turns.results import reminder
from given_messages import given, usual

RUN = uuid4()
LIMIT = 2_000
FILE, POINTER = "100644", "160000"
AUTHOR = ("-c", "user.name=Any", "-c", "user.email=any@example.org")
# Git takes any commit for a pointer. It does not look for it.
ELSEWHERE = "0a" * 20

with_links = pytest.mark.skipif(
    sys.platform == "win32", reason="no command makes a link in a copy on Windows"
)


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True
    )
    return done.stdout.decode().rstrip("\n")


def _begin(folder: Path, *, commits: bool) -> Path:
    """Begin a repository in a new folder that has one file."""
    folder.mkdir(parents=True)
    (folder / "file.txt").write_text("words")
    _git(folder, "init", "--quiet")
    if commits:
        _git(folder, "add", "file.txt")
        _git(folder, *AUTHOR, "commit", "--quiet", "--message", "Any")
    return folder


def _point(repository: Path, name: str) -> None:
    """Let a repository have a submodule that nobody fetched."""
    entry = f"{POINTER},{ELSEWHERE},{name}"
    _git(repository, "update-index", "--add", "--cacheinfo", entry)
    (repository / name).mkdir()


class Copy:
    """The working copy of an agent, and what its worker does with it."""

    def __init__(self, source: Path, copies: Path, largest: int | None) -> None:
        copies.mkdir()
        made_from = given(
            Source,
            repository=source.name,
            branch=None,
            commit=None,
            thread_branch=None,
            remote=None,
            largest_file=largest,
        )
        repositories = Repositories(source.parent)
        self.copies = Copies(repositories, copies, source=made_from)
        self.workplace = given(Workplace, owner=uuid4(), origin=None)
        self.parts = self.copies.open(RUN, self.workplace, new=True)
        self.folder = self.parts.working_copy
        # Where the copy lies once its work is stored.
        self.closed = copies / f"{self.workplace.owner}.closing" / "working-copy"
        self._source = source

    def begin(self, name: str, *, commits: bool = True) -> Path:
        return _begin(self.folder / name, commits=commits)

    def second_tree(self, name: str, branch: str = "other") -> Path:
        """Begin a second working tree of the copy, with one file that is new there."""
        _git(self.folder, "worktree", "add", "--quiet", "-b", branch, name)
        folder = self.folder / name
        (folder / "new.txt").write_text("words")
        return folder

    def commit(self) -> tuple[int, str]:
        """Commit everything as an agent does. Return the code and what Git says."""
        _git(self.folder, "add", "--all")
        done = subprocess.run(
            ["git", "commit", "--quiet", "--message", "Work"],
            cwd=self.folder,
            check=False,
            capture_output=True,
            encoding="utf-8",
        )
        return done.returncode, done.stderr

    def follow(self, said: str, begin: str, name: str) -> None:
        """Run the command of a refusal that begins like this, for one folder."""
        (command,) = (one for one in said.splitlines() if one.startswith(begin))
        command = command.replace("<folder>", shlex.quote(name))
        # Git brings a shell of its own along, also on Windows.
        command = command.replace("<name>", "put-away")
        _git(self.folder, "-c", f"alias.follow=!{command}", "follow")

    def stored(self) -> dict[str, str]:
        """Store the work. Return what is new in the branch, each with its kind."""
        stored = self.copies.store(RUN, self.workplace)
        assert stored is not None
        before, after = (
            _git(self._source, "ls-tree", "-r", "-z", commit).split("\0")[:-1]
            for commit in ("HEAD", stored.branch)
        )
        entries = (one.partition("\t") for one in after if one not in before)
        return {path: about.split()[0] for about, _, path in entries}


Open = Callable[[int | None], Copy]


@pytest.fixture
def open_copy(trial_repository: Path, tmp_path: Path) -> Open:
    """Open a copy with a limit for the files of a commit, or without one."""
    return lambda largest: Copy(trial_repository, tmp_path / "copies", largest)


@pytest.fixture
def copy(open_copy: Open) -> Copy:
    return open_copy(None)


@pytest.mark.parametrize("commits", [False, True])
def test_the_files_of_an_inner_repository_are_stored(
    copy: Copy, tmp_path: Path, commits: bool
) -> None:
    # The last one lies inside of the first.
    names = ["two", "drei und ä", "deep/er/three", " space", "two/in/four"]
    for name in names:
        copy.begin(name, commits=commits)
    (copy.folder / "plain.txt").write_text("words")
    files = {"plain.txt", *(f"{name}/file.txt" for name in names)}
    assert copy.stored() == dict.fromkeys(files, FILE)
    # What Git kept in there goes with the workplace.
    copy.copies.remove(copy.workplace)
    assert list((tmp_path / "copies").iterdir()) == []


def test_a_repository_that_keeps_its_history_elsewhere_is_no_other_case(
    copy: Copy, tmp_path: Path
) -> None:
    folder = copy.begin("two")
    # A file leads to the history then, as in a second working tree.
    _git(folder, "init", "--quiet", "--separate-git-dir", str(tmp_path / "elsewhere"))
    assert (folder / ".git").is_file()
    assert copy.stored() == {"two/file.txt": FILE}
    assert (tmp_path / "elsewhere" / "HEAD").is_file()


@pytest.mark.parametrize("gone", [False, True])
@pytest.mark.parametrize("committed", [False, True])
def test_a_pointer_of_an_agent_becomes_the_files(
    copy: Copy, committed: bool, gone: bool
) -> None:
    folder = copy.begin("two")
    copy.begin("two/in/four")
    _git(copy.folder, "add", "--all")
    if committed:
        # An agent can go around the hook.
        _git(copy.folder, "commit", "--quiet", "--no-verify", "--message", "Work")
    if gone:
        remove_folder(folder / ".git")
    assert copy.stored() == dict.fromkeys(
        ("two/file.txt", "two/in/four/file.txt"), FILE
    )


def test_many_pointers_go_at_once(copy: Copy, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inner_repositories, "_AT_ONCE", 2)
    names = [f"folder-{number}" for number in range(5)]
    for name in names:
        copy.begin(name)
    _git(copy.folder, "add", "--all")
    assert copy.stored() == dict.fromkeys((f"{one}/file.txt" for one in names), FILE)


def test_what_stays_out_of_a_branch_stays_out(open_copy: Open) -> None:
    copy = open_copy(LIMIT)
    with (copy.folder / ".gitignore").open("a") as ignored:
        ignored.write("out/\n*.log\n")
    copy.begin("out/five", commits=False)
    copy.second_tree("out/tree")
    folder = copy.begin("two")
    (folder / "run.log").write_text("words")
    (folder / "large.txt").write_text("a" * (LIMIT + 1))
    _git(copy.folder, "add", "--all")
    _git(copy.folder, "commit", "--quiet", "--no-verify", "--message", "Work")
    # On a drive of Windows every file of the project looks like a program to Linux.
    assert set(copy.stored()) == {".gitignore", "two/file.txt"}
    # Nobody touches what Git ignores.
    assert (copy.closed / "out" / "five" / ".git").is_dir()
    assert (copy.closed / "out" / "tree" / "new.txt").is_file()


def test_a_repository_without_a_file_leaves_no_branch(copy: Copy) -> None:
    (copy.folder / "two").mkdir()
    _git(copy.folder / "two", "init", "--quiet")
    assert copy.copies.store(RUN, copy.workplace) is None


@pytest.mark.parametrize("committed", [False, True])
def test_a_second_working_tree_is_left_out(copy: Copy, committed: bool) -> None:
    folder = copy.second_tree("tree")
    _git(folder, "add", "new.txt")
    _git(folder, "commit", "--quiet", "--message", "New")
    _git(copy.folder, "merge", "--quiet", "other")
    # What is not merged is not stored.
    (folder / "late.txt").write_text("words")
    if committed:
        _git(copy.folder, "add", "--all")
        _git(copy.folder, "commit", "--quiet", "--no-verify", "--message", "Work")
    assert copy.stored() == {"new.txt": FILE}
    # The folder goes with the workplace.
    assert not (copy.closed / "tree").exists()


# The first lead of these is the one that Git writes on this machine. It leads nowhere
# once the workplace is closed. Then Git takes the folder for a plain one.
@pytest.mark.parametrize(
    "leads_to",
    [
        None,
        "/workplace/working-copy/.git/worktrees/tree",
        "../../.git/worktrees/tree",
    ],
)
def test_a_second_working_tree_is_known_by_the_end_of_a_path(
    copy: Copy, leads_to: str | None
) -> None:
    folder = copy.second_tree("deep/tree")
    # Its files can all lie deeper.
    _git(folder, "rm", "--quiet", "-r", ".")
    (folder / "docs").mkdir()
    (folder / "new.txt").rename(folder / "docs" / "new.txt")
    if leads_to is not None:
        # Git hides the file on Windows. Such a one cannot be written anew.
        (folder / ".git").unlink()
        (folder / ".git").write_text(f"gitdir: {leads_to}\n")
    (copy.folder / "deep" / "plain.txt").write_text("words")
    assert copy.stored() == {"deep/plain.txt": FILE}


def test_what_lies_in_a_second_working_tree_is_left_out_with_it(copy: Copy) -> None:
    folder = copy.second_tree("tree")
    _git(folder, "worktree", "add", "--quiet", "-b", "third", "inner")
    copy.begin("tree/two")
    # This one lies in another repository, which is taken in.
    copy.begin("three")
    copy.second_tree("three/tree", "fourth")
    assert copy.stored() == {"three/file.txt": FILE}


def test_a_copy_with_a_second_working_tree_alone_leaves_no_branch(copy: Copy) -> None:
    copy.second_tree("tree")
    assert copy.copies.store(RUN, copy.workplace) is None


def test_other_folders_are_not_taken_for_a_second_working_tree(copy: Copy) -> None:
    copy.second_tree("tree")
    # This one is a second working tree of another repository, under the same name.
    folder = copy.begin("two")
    _git(folder, "worktree", "add", "--quiet", "-b", "other", "tree")
    # The copy knows none of this name.
    (copy.folder / "three").mkdir()
    (copy.folder / "three" / "file.txt").write_text("words")
    (copy.folder / "three" / ".git").write_text("gitdir: ../.git/worktrees/gone\n")
    files = ("two/file.txt", "two/tree/file.txt", "three/file.txt")
    assert copy.stored() == dict.fromkeys(files, FILE)


@pytest.mark.parametrize("commit", [ELSEWHERE, "0b" * 20])
def test_a_submodule_of_the_project_stays(
    trial_repository: Path, open_copy: Open, commit: str
) -> None:
    _point(trial_repository, "library")
    _git(trial_repository, *AUTHOR, "commit", "--quiet", "--message", "Point")
    copy = open_copy(None)
    # Git does not look into its folder. An agent can let it point to another commit.
    (copy.folder / "library" / "file.txt").write_text("words")
    entry = f"{POINTER},{commit},library"
    _git(copy.folder, "update-index", "--cacheinfo", entry)
    copy.begin("two")
    changed = {} if commit == ELSEWHERE else {"library": POINTER}
    assert copy.stored() == {"two/file.txt": FILE} | changed
    assert _git(copy.closed, "rev-parse", "HEAD:library") == commit


def test_a_submodule_that_a_merge_brings_stays(copy: Copy) -> None:
    _point(copy.folder, "library")
    # The hook lets it pass.
    assert copy.commit() == (0, "")
    copy.begin("two")
    assert copy.stored() == {"library": POINTER, "two/file.txt": FILE}


def test_a_folder_that_went_after_it_was_staged_leaves_nothing(copy: Copy) -> None:
    for name in ("two", "three"):
        copy.begin(name)
    _git(copy.folder, "add", "--all")
    for name in ("two", "three"):
        remove_folder(copy.folder / name)
    (copy.folder / "three").write_text("words")
    assert copy.stored() == {"three": FILE}


@with_links
def test_a_link_in_the_place_of_the_inner_repository_moves_alone(
    copy: Copy, tmp_path: Path
) -> None:
    outside = _begin(tmp_path / "outside", commits=True)
    (copy.folder / "two").mkdir()
    (copy.folder / "two" / "file.txt").write_text("words")
    (copy.folder / "two" / ".git").symlink_to(outside / ".git")
    assert copy.stored() == {"two/file.txt": FILE}
    assert _git(outside, "status", "--short") == ""


@with_links
def test_a_link_in_the_path_to_an_inner_repository_is_not_followed(
    copy: Copy, tmp_path: Path
) -> None:
    outside = _begin(tmp_path / "outside" / "two", commits=True)
    copy.begin("folder/two")
    _git(copy.folder, "add", "--all")
    remove_folder(copy.folder / "folder")
    (copy.folder / "folder").symlink_to(outside.parent)
    assert copy.stored() == {"folder": "120000"}
    assert _git(outside, "status", "--short") == ""


@with_links
def test_a_link_that_comes_at_the_last_moment_is_refused(
    copy: Copy, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = _begin(tmp_path / "outside", commits=True)
    copy.begin("two")

    def after_a_change(root: Path, place: Path, target: Path) -> None:
        place.parent.rename(place.parent.with_name("moved"))
        place.parent.symlink_to(outside)
        move(root, place, target)

    monkeypatch.setattr(inner_repositories, "move", after_a_change)
    with pytest.raises(CopyError, match="could not be stored"):
        copy.copies.store(RUN, copy.workplace)
    assert _git(outside, "status", "--short") == ""


@pytest.mark.parametrize("largest", [LIMIT, None])
def test_a_commit_that_would_lack_files_is_refused(
    open_copy: Open, largest: int | None
) -> None:
    copy = open_copy(largest)
    (copy.folder / "plain.txt").write_text("words")
    copy.begin("drei und ä")
    code, said = copy.commit()
    assert code != 0
    assert "None of the files in there would be in the commit:\ndrei und ä\n" in said
    assert "plain.txt" not in said
    # What the text says helps.
    copy.follow(said, "mv ", "drei und ä")
    assert copy.commit() == (0, "")
    shown = _git(copy.folder, "show", "--format=", "--name-only", "-z").split("\0")
    assert shown[:-1] == ["drei und ä/file.txt", "plain.txt"]


def test_an_agent_is_not_reminded_of_what_it_put_away(copy: Copy) -> None:
    copy.begin("two")
    _, said = copy.commit()
    copy.follow(said, "mv ", "two")
    (copy.parts.temp / "report.md").write_text("words")
    kind = AgentType.model_construct(
        **usual(AgentType, workplace="own", tools=("save_result",))
    )
    briefing = Briefing.model_construct(
        **usual(Briefing, type=kind, max_requests=50, largest_file=None, console=None)
    )
    text = reminder(briefing, copy.parts, Known(answers=1), 1)
    assert text is not None
    names = [one for one in text.splitlines() if one.startswith("- ")]
    assert names == ["- temp: report.md"]


def test_an_agent_can_leave_such_a_folder_out(copy: Copy) -> None:
    (copy.folder / "plain.txt").write_text("words")
    copy.begin("two")
    _, said = copy.commit()
    copy.follow(said, "git rm ", "two")
    assert copy.commit() == (0, "")
    assert copy.stored() == {"plain.txt": FILE}


def test_a_refusal_says_how_to_remove_a_second_working_tree(copy: Copy) -> None:
    (copy.folder / "plain.txt").write_text("words")
    folder = copy.second_tree("a tree")
    code, said = copy.commit()
    assert code != 0
    assert "is a second working tree:\na tree\nIt holds" in said
    assert "a repository of its own" not in said
    # Git keeps what is not committed there.
    with pytest.raises(subprocess.CalledProcessError):
        copy.follow(said, "git rm ", "a tree")
    _git(folder, "add", "new.txt")
    _git(folder, "commit", "--quiet", "--message", "New")
    copy.follow(said, "git rm ", "a tree")
    assert copy.commit() == (0, "")
    _git(copy.folder, "merge", "--quiet", "--no-edit", "other")
    assert copy.stored() == {"plain.txt": FILE, "new.txt": FILE}


def test_a_pointer_whose_repository_is_gone_is_refused_too(copy: Copy) -> None:
    folder = copy.begin("two")
    _git(copy.folder, "add", "--all")
    remove_folder(folder / ".git")
    code, said = copy.commit()
    assert code != 0
    copy.follow(said, "mv ", "two")
    assert copy.commit() == (0, "")
    assert copy.stored() == {"two/file.txt": FILE}


def test_a_refusal_names_large_files_and_folders(open_copy: Open) -> None:
    copy = open_copy(LIMIT)
    (copy.folder / "large.txt").write_text("a" * (LIMIT + 1))
    copy.begin("two")
    copy.second_tree("tree")
    # A setting of the copy hides a pointer from most calls of Git.
    _git(copy.folder, "config", "diff.ignoreSubmodules", "all")
    _, said = copy.commit()
    assert "megabytes:\nlarge.txt\nTake" in said
    assert "working tree:\ntree\nIt" in said
    assert "in the commit:\ntwo\nTo" in said


def test_the_copy_of_an_agent_below_begins_with_the_files(copy: Copy) -> None:
    copy.begin("two")
    _, said = copy.commit()
    copy.follow(said, "mv ", "two")
    assert copy.commit() == (0, "")
    below = given(Workplace, owner=uuid4(), origin=copy.workplace.owner)
    folder = copy.copies.open(RUN, below, new=True).working_copy
    assert (folder / "two" / "file.txt").read_text() == "words"
