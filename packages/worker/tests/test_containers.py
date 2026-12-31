"""A command sees its working copy and nothing else of the machine."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.turns import Source, Workplace
from benethos_officina_worker.copies.branches import branch_of
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.containers import (
    Box,
    ContainerError,
    Containers,
    Ended,
)
from benethos_officina_worker.shared.parts import PartGoneError, Parts
from benethos_officina_worker.tools.commands import in_words
from given_copies import copies_of
from given_messages import given

RUN = uuid4()


def _docker(*arguments: str) -> str:
    done = subprocess.run(
        ["docker", *arguments], check=False, capture_output=True, text=True
    )
    return done.stdout.strip()


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


class Place:
    """Working copies whose containers a test leaves behind."""

    def __init__(self, source: Path, folder: Path, image: str) -> None:
        folder.mkdir()
        self.source, self.folder = source, folder
        self.containers = Containers(image)
        self.copies = copies_of(source, folder, self.containers)
        self.made: list[UUID] = []

    def copy(self, origin: Workplace | None = None) -> tuple[Workplace, Path]:
        copy = given(Workplace, owner=uuid4(), origin=origin and origin.owner)
        self.made.append(copy.owner)
        return copy, self.copies.open(RUN, copy, new=True).working_copy

    async def run(
        self,
        copy: Workplace,
        command: str,
        *,
        network: bool = False,
        within: float = 30,
    ) -> Ended:
        return await self.copies.command(copy, command, network=network, within=within)

    async def works(self, copy: Workplace, command: str) -> str:
        ended = await self.run(copy, command)
        assert ended.code == 0, ended.output
        return ended.output.strip()


@pytest.fixture
def place(
    sandbox_image: str, trial_repository: Path, tmp_path: Path
) -> Iterator[Place]:
    place = Place(trial_repository, tmp_path / "copies", sandbox_image)
    yield place
    for owner in place.made:
        place.containers.remove(f"officina-{owner.hex}")


def _left(copy: Workplace) -> str:
    """Return the containers and networks that are left of a copy."""
    name = f"name=officina-{copy.owner.hex}"
    return _docker("ps", "--all", "--quiet", "--filter", name) + _docker(
        "network", "ls", "--quiet", "--filter", name
    )


async def test_a_command_works_on_the_files_of_the_copy(place: Place) -> None:
    copy, folder = place.copy()
    assert await place.works(copy, "echo words > new.txt; pwd; id -u") == (
        f"/workplace/working-copy\n{os.getuid()}"
    )
    # The worker reads and removes what a command wrote.
    assert (folder / "new.txt").read_text() == "words\n"
    ended = await place.run(copy, "python -B -m unittest")
    assert ended.code == 1
    assert "Ran 6 tests" in ended.output


async def test_a_command_reaches_the_shell_as_it_is(place: Place) -> None:
    copy, _ = place.copy()
    assert await place.works(copy, "echo '$HOME' \"a  b\" | cat; echo ü") == (
        "$HOME a  b\nü"
    )
    ended = await place.run(copy, "--help")
    assert (ended.code, "not found" in ended.output) == (127, True)


async def test_a_command_writes_nowhere_but_in_the_workplace(place: Place) -> None:
    copy, _ = place.copy()
    for target in ("/file", "/etc/file", "/var/file", "/workplace/../file"):
        ended = await place.run(copy, f"echo words > {target}")
        assert ended.code != 0, target
    await place.works(copy, "echo words > /tmp/file")
    assert await place.works(copy, "grep CapEff /proc/self/status") == (
        "CapEff:\t0000000000000000"
    )


async def test_the_system_holds_the_limits_of_a_sandbox(place: Place) -> None:
    copy, _ = place.copy()
    asked = "grep NoNewPrivs /proc/self/status | cut -f 2"
    limits = "cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/pids.max"
    for network in (False, True):
        ended = await place.run(copy, f"{asked}; {limits}", network=network)
        assert ended.output.split() == ["1", "1073741824", "256"]


async def test_a_command_sees_all_parts_of_its_workplace(place: Place) -> None:
    copy, folder = place.copy()
    assert await place.works(copy, "ls ..") == "skills\ntemp\nworking-copy"
    await place.works(copy, "echo words > ../temp/notes.txt")
    assert Parts(folder.parent).temp.joinpath("notes.txt").read_text() == "words\n"
    # An agent that tidies up gets the part back, and work goes on.
    await place.works(copy, "rm -r ../temp && echo words > new.txt")
    assert await place.works(copy, "ls -A ../temp; ls new.txt") == "new.txt"
    stored = place.copies.store(RUN, copy)
    assert stored is not None
    changed = _git(place.source, "diff", "--name-only", f"HEAD..{stored.branch}")
    assert changed == "new.txt"


async def test_an_agent_reads_why_a_large_file_is_not_committed(place: Place) -> None:
    repositories = Repositories(place.source.parent)
    source = given(
        Source,
        repository=place.source.name,
        branch=None,
        commit=None,
        thread_branch=None,
        remote=None,
        largest_file=1_000_000,
    )
    place.copies = Copies(repositories, place.folder, place.containers, source)
    above, _ = place.copy()
    below, folder = place.copy(above)
    for copy in (above, below):
        await place.works(copy, "echo words > new.txt; truncate -s 1000001 large.bin")
        ended = await place.run(copy, "git add . && git commit -m Work")
        assert ended.code == 1
        assert "These files are above 1 megabytes:\nlarge.bin\n" in ended.output
    # What is not committed at the end is looked at too.
    stored = place.copies.store(RUN, below)
    assert stored is not None
    assert (folder.parent.with_suffix(".closing") / "working-copy/large.bin").exists()
    files = await place.works(above, f"git ls-tree --name-only {stored.branch}")
    assert "new.txt" in files.split()
    assert "large.bin" not in files.split()


async def test_git_in_the_container_names_what_is_in_the_repository(
    place: Place,
) -> None:
    copy, _ = place.copy()
    # Git runs in a container from the first question on, also before any command.
    assert place.copies.in_repository(copy, "README.md", 5)
    # A command can change the settings of Git, so Git runs where the command ran.
    await place.works(
        copy,
        "mkdir -p docs out && echo words | tee 'docs/Über uns [1].md' > out/table.csv"
        " && echo out/ > .gitignore"
        " && git config core.excludesFile /workplace/temp/more"
        " && echo '*.log' > ../temp/more && echo words > run.log",
    )
    found = {
        name: place.copies.in_repository(copy, name, 5)
        for name in ("docs/Über uns [1].md", "out/table.csv", "run.log", "gone.md")
    }
    assert found == {
        "docs/Über uns [1].md": True,
        "out/table.csv": False,
        "run.log": False,
        "gone.md": False,
    }
    stored = place.copies.store(RUN, copy)
    assert stored is not None
    changed = _git(place.source, "ls-tree", "-r", "-z", "--name-only", stored.branch)
    assert "docs/Über uns [1].md" in changed.split("\0")
    assert not {"out/table.csv", "run.log"} & set(changed.split("\0"))


async def test_the_files_of_a_repository_inside_of_a_copy_are_stored(
    place: Place,
) -> None:
    copy, folder = place.copy()
    author = "-c user.name=Any -c user.email=any@example.org"
    await place.works(
        copy,
        "for name in one two three; do"
        " mkdir $name && echo words > $name/file.txt && git init -q $name; done"
        f" && git -C two add . && git -C two {author} commit -qm Any"
        # A link leads to the third one. It lies in the part for work in between.
        " && mv three/.git ../temp/ && ln -s ../../temp/.git three/.git",
    )
    ended = await place.run(copy, "git add two && git commit -qm Work")
    assert ended.code != 0
    assert "would be in the commit:\ntwo\n" in ended.output
    (command,) = (one for one in ended.output.splitlines() if one.startswith("mv "))
    await place.works(copy, command.replace("<folder>", "two").replace("<name>", "2"))
    await place.works(copy, "git commit -qm Work")
    # The worker does the same for the other two.
    stored = place.copies.store(RUN, copy)
    assert stored is not None
    changed = _git(place.source, "diff", "--name-only", f"HEAD..{stored.branch}")
    assert changed.split() == ["one/file.txt", "three/file.txt", "two/file.txt"]
    temp = folder.parent.with_suffix(".closing") / "temp"
    assert (temp / ".git" / "HEAD").is_file()
    place.copies.remove(copy)
    assert list(place.folder.iterdir()) == []


async def test_a_second_working_tree_of_a_copy_is_left_out(place: Place) -> None:
    copy, _ = place.copy()
    await place.works(
        copy,
        "git worktree add -q -b other tree && cd tree && echo words > new.txt"
        " && git add new.txt && git commit -qm New && cd .. && git merge -q other",
    )
    # The path in there is the one of the container.
    assert "/workplace/working-copy/.git/" in await place.works(copy, "cat tree/.git")
    stored = place.copies.store(RUN, copy)
    assert stored is not None
    changed = _git(place.source, "diff", "--name-only", f"HEAD..{stored.branch}")
    assert changed.split() == ["new.txt"]
    place.copies.remove(copy)
    assert list(place.folder.iterdir()) == []


async def test_a_command_begins_in_the_part_for_work_when_there_is_no_copy(
    place: Place,
) -> None:
    workplace = given(Workplace, owner=uuid4(), has_copy=False, origin=None)
    place.made.append(workplace.owner)
    parts = place.copies.open(RUN, workplace, new=True)
    said = await place.works(workplace, "echo words > new.txt; pwd; ls ..")
    assert said == "/workplace/temp\nskills\ntemp"
    assert (parts.temp / "new.txt").read_text() == "words\n"
    # An agent that tidies up can remove the folder it works in.
    await place.works(workplace, "rm -r ../temp")
    assert await place.works(workplace, "ls -A") == ""
    assert place.copies.store(RUN, workplace) is None
    place.copies.remove(workplace)
    assert _left(workplace) == ""
    assert list(place.folder.iterdir()) == []


@pytest.mark.parametrize("name", ["working-copy", "temp", "skills"])
async def test_a_part_that_a_command_makes_a_link_is_not_followed(
    place: Place, tmp_path: Path, name: str
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    copy, folder = place.copy()
    await place.works(copy, f"cd .. && rm -rf {name} && ln -s {outside} {name}")
    parts = Parts(folder.parent)
    with pytest.raises(PartGoneError, match=name):
        getattr(parts, name.replace("-", "_"))
    if name == "working-copy":
        with pytest.raises(CopyError, match="could not be stored"):
            place.copies.store(RUN, copy)
        place.copies.give_up(copy)
    else:
        assert place.copies.store(RUN, copy) is None
        place.copies.remove(copy)
    assert list(outside.iterdir()) == []


async def test_a_command_sees_neither_the_source_nor_another_copy(
    place: Place,
) -> None:
    first, _ = place.copy()
    second, folder = place.copy()
    (folder / "private.txt").write_text("private")
    for path in (folder, folder.parent, place.source):
        assert (await place.run(first, f"ls {path}")).code != 0
    # It fails at the folders that it may not read, and lists nothing.
    find = "find / -name private.txt -not -path '/proc/*' 2>/dev/null"
    assert (await place.run(first, find)).output == ""
    found = "/workplace/working-copy/private.txt\n"
    assert (await place.run(second, find)).output == found


async def test_no_credential_of_the_worker_reaches_a_command(
    place: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "docker"
    settings.mkdir()
    # Docker hands a proxy with its password on to every container by itself.
    proxy = {"httpProxy": "http://name:private@proxy.example"}
    (settings / "config.json").write_text(json.dumps({"proxies": {"default": proxy}}))
    monkeypatch.setenv("DOCKER_CONFIG", str(settings))
    monkeypatch.setenv("OFFICINA_WORKER_GATEWAY_KEY", "private")
    copy, _ = place.copy()
    variables = await place.works(copy, "env; cat /proc/1/environ")
    assert "HOME=/tmp" in variables
    assert "private" not in variables
    assert "OFFICINA" not in variables


async def test_a_command_has_a_network_only_when_it_may(place: Place) -> None:
    copy, _ = place.copy()
    # The table of routes begins with one line of names.
    routes = "tail -n +2 /proc/net/route | wc -l"
    assert await place.works(copy, routes) == "0"
    ended = await place.run(copy, routes, network=True)
    assert int(ended.output) > 0
    # Both see the same copy.
    await place.works(copy, "echo words > new.txt")
    assert (await place.run(copy, "cat new.txt", network=True)).output == "words\n"


async def test_a_container_with_a_network_reaches_no_other_one(place: Place) -> None:
    first, _ = place.copy()
    second, _ = place.copy()
    serve = "python -m http.server 8000 >/dev/null 2>&1 & sleep 1"
    assert (await place.run(first, serve, network=True)).code == 0
    name = f"officina-{first.owner.hex}-network"
    form = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
    address = _docker("inspect", "--format", form, name)
    assert address
    for host in (address, name):
        ask = (
            'python -c "import urllib.request as r;'
            f" print(r.urlopen('http://{host}:8000', timeout=3).status)\""
        )
        assert (await place.run(first, ask, network=True)).output == "200\n"
        assert (await place.run(second, ask, network=True)).code != 0


async def test_a_command_cannot_take_all_of_the_machine(place: Place) -> None:
    copy, folder = place.copy()
    group = "/sys/fs/cgroup"
    asked = f"cat {group}/memory.max {group}/memory.swap.max {group}/pids.max"
    assert (await place.works(copy, asked)).split() == ["1073741824", "0", "256"]
    share, period = (await place.works(copy, f"cat {group}/cpu.max")).split()
    assert int(share) == min(os.cpu_count() or 1, 4) * int(period)
    # ``ulimit`` counts a file in blocks of 512 bytes.
    assert await place.works(copy, "ulimit -f; ulimit -c") == "3906250\n0"
    ended = await place.run(copy, "truncate -s 2000000001 large.bin")
    assert ended.code != 0
    ended = await place.run(copy, "python -c 'import os; os.abort()'")
    assert ended.code != 0
    assert await place.works(copy, "git status --short -- '*core*'") == ""


async def test_a_command_ends_at_its_time_limit(place: Place) -> None:
    copy, _ = place.copy()
    ended = await place.run(copy, "echo begun; sleep 60", within=1)
    assert ended.too_long
    assert ended.output == "begun\n"
    # Also one that does not listen, and nothing runs on.
    ended = await place.run(copy, "trap '' TERM; while :; do :; done", within=1)
    assert ended.too_long
    # The limit counts for a pipe as a whole.
    assert (await place.run(copy, "sleep 60 | cat", within=1)).too_long
    running = "cat /proc/[0-9]*/cmdline | tr '\\0' ' ' | grep -c 'while :' || true"
    assert int(await place.works(copy, running)) <= 1


@pytest.mark.parametrize(
    ("command", "code"),
    [
        ("false | cat", 1),
        ("true | cat", 0),
        ("exit 3 | exit 4 | cat", 4),
        ("false; true", 0),
        # A program whose reader has gone is ended by a signal.
        ("seq 100000 | head -1", 141),
    ],
)
async def test_a_pipe_ends_with_the_code_of_the_part_that_failed(
    command: str, code: int, place: Place
) -> None:
    copy, _ = place.copy()
    assert (await place.run(copy, command)).code == code


async def test_the_model_learns_why_a_pipe_ended_early(place: Place) -> None:
    copy, _ = place.copy()
    ended = await place.run(copy, "echo one; seq 100000 | head -1 && echo two")
    told = in_words(ended, 300.0)
    assert "exit code 141. A later part of a pipe, such as `head`" in told
    assert told.endswith(" did not run.\none\n1")


async def test_the_middle_of_a_long_output_is_left_out(place: Place) -> None:
    copy, _ = place.copy()
    ended = await place.run(copy, "seq 100000; exit 3")
    assert (ended.code, ended.too_much) == (3, False)
    assert ended.output.startswith("1\n2\n")
    assert ended.output.endswith("99999\n100000\n")
    assert "bytes are left out here" in ended.output
    assert len(ended.output) < 16_000


async def test_an_output_without_an_end_is_not_read_to_the_end(place: Place) -> None:
    copy, _ = place.copy()
    ended = await place.run(copy, "yes", within=20)
    assert ended.too_much
    assert not ended.too_long


async def test_a_caller_that_is_cancelled_does_not_wait(place: Place) -> None:
    copy, _ = place.copy()
    await place.works(copy, "true")
    running = asyncio.create_task(place.run(copy, "sleep 20"))
    await asyncio.sleep(0.5)
    running.cancel()
    # Well before the command ends, also on a busy machine.
    async with asyncio.timeout(10):
        with pytest.raises(asyncio.CancelledError):
            await running
        # The thread is free again too.
        await asyncio.get_running_loop().shutdown_default_executor()


@pytest.mark.parametrize("network", [False, True])
async def test_a_command_ends_in_the_sandbox_when_its_caller_is_cancelled(
    place: Place, network: bool
) -> None:
    copy, folder = place.copy()
    write = "sh -c 'while true; do date +%N > {0}; sleep 0.05; done'"
    behind = "setsid " + write.format("behind") + " >/dev/null 2>&1 &"
    earlier = "setsid " + write.format("earlier") + " >/dev/null 2>&1 &"
    await place.run(copy, earlier, network=network)
    command = f"{behind} {write.format('front')}"
    running = asyncio.create_task(place.run(copy, command, network=network))
    async with asyncio.timeout(10):
        while not all((folder / name).exists() for name in ("behind", "front")):
            await asyncio.sleep(0.05)
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running
    names = ("behind", "front", "earlier")
    before = [(folder / name).stat().st_mtime_ns for name in names]
    await asyncio.sleep(0.5)
    after = [(folder / name).stat().st_mtime_ns for name in names]
    assert after[:2] == before[:2]
    # What an earlier command left running is not part of it.
    assert after[2] != before[2]


async def test_a_sandbox_that_is_full_is_started_anew(place: Place) -> None:
    copy, _ = place.copy()
    fill = "for i in $(seq 300); do setsid sleep 60 >/dev/null 2>&1 & done; wait"
    ended = await place.run(copy, fill)
    assert ended.was_full
    assert "What ran in the background has ended." in in_words(ended, 300.0)
    assert await place.works(copy, "echo words | cat") == "words"
    # A command that fails for another reason ends nothing.
    await place.works(copy, "sleep 60 >/dev/null 2>&1 &")
    assert not (await place.run(copy, "false")).was_full
    assert await place.works(copy, "grep -c sleep /proc/[0-9]*/comm | grep -c :1")


async def test_two_workers_share_the_container_of_a_copy(place: Place) -> None:
    copy, _ = place.copy()
    ended = await asyncio.gather(*[place.run(copy, "true") for _ in range(4)])
    assert [one.code for one in ended] == [0] * 4
    # A machine that was started again has lost it.
    _docker("kill", f"officina-{copy.owner.hex}")
    await place.works(copy, "true")


async def test_what_a_command_leaves_behind_for_git_never_runs_here(
    place: Place, tmp_path: Path
) -> None:
    copy, folder = place.copy()
    mark = tmp_path / "ran-here"
    program = f"#!/bin/sh\ntouch {mark}\ntouch /tmp/ran\ncat\n"
    (folder / "program").write_text(program)
    await place.works(
        copy,
        "chmod +x program && mkdir -p .git/hooks"
        " && for hook in pre-commit post-commit reference-transaction; do"
        " cp program .git/hooks/$hook; done"
        " && git config core.hooksPath .git/hooks"
        " && git config core.fsmonitor ./program"
        " && git config filter.f.clean ./program"
        " && echo '*.txt filter=f' > .gitattributes && echo words > new.txt",
    )
    stored = place.copies.store(RUN, copy)
    assert stored is not None
    assert stored.branch == branch_of(RUN, copy.owner)
    assert _git(place.source, "show", f"{stored.branch}:new.txt") == "words"
    assert _git(place.source, "status", "--short") == ""
    place.copies.remove(copy)
    assert not mark.exists()
    assert list(place.folder.iterdir()) == []
    assert _left(copy) == ""


async def test_a_copy_below_one_with_commands_comes_and_goes(place: Place) -> None:
    above, _ = place.copy()
    await place.works(
        above,
        "echo above > above.txt && git add . && git commit -qm Work && git tag one"
        " && git checkout -q --detach && echo open > open.txt",
    )
    below, folder = place.copy(above)
    assert (folder / "above.txt").read_text() == "above\n"
    assert not (folder / "open.txt").exists()
    assert _git(folder, "branch", "--format=%(refname:short)") == (
        branch_of(RUN, below.owner)
    )
    assert _git(folder, "tag") == "one"
    await place.works(below, "echo below > below.txt")
    with pytest.raises(CopyError):
        place.copies.store(RUN, above)
    # The failed try has closed nothing.
    stored = place.copies.store(RUN, below)
    assert stored is not None
    assert stored.origin == above.owner
    place.copies.remove(below)
    assert await place.works(above, f"git show {stored.branch}:below.txt") == "below"
    assert await place.works(above, "cat open.txt; ls /tmp; ls ../.cache") == "open"


async def test_a_copy_without_a_commit_since_its_begin_stores_nothing(
    place: Place,
) -> None:
    copy, _ = place.copy()
    await place.works(copy, "git status")
    assert place.copies.store(RUN, copy) is None
    place.copies.remove(copy)
    assert _left(copy) == ""


async def test_what_a_command_left_running_ends_before_the_work_is_stored(
    place: Place,
) -> None:
    copy, _ = place.copy()
    await place.works(
        copy, "(while :; do date +%N > a.txt; done) >/dev/null 2>&1 & sleep 0.2"
    )
    assert place.copies.store(RUN, copy) is not None
    # A closed copy takes no command any more.
    with pytest.raises(CopyError):
        await place.run(copy, "true")
    folder = place.folder / f"{copy.owner}.closing" / "working-copy"
    assert _git(folder, "status", "--short") == ""


async def test_a_folder_that_a_command_closed_is_removed(
    place: Place, tmp_path: Path
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("words")
    outside.chmod(0o640)
    copy, _ = place.copy()
    await place.works(
        copy,
        f"mkdir -p shut/in && touch shut/in/file && ln -s {outside} shut/link"
        " && chmod 000 shut/in && chmod 500 shut",
    )
    place.copies.remove(copy)
    assert list(place.folder.iterdir()) == []
    assert (outside.stat().st_mode & 0o777, outside.read_text()) == (0o640, "words")


async def test_no_container_comes_back_when_its_workplace_goes(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a stop another worker can still be at work in the same copy."""
    copy, folder = place.copy()
    await place.works(copy, "echo words > new.txt")
    assert place.copies.store(RUN, copy) is not None
    remove = place.containers.remove

    def remove_too_early(name: str) -> None:
        remove(name)
        # The other worker runs Git once more, at this very moment.
        with suppress(ContainerError):
            place.containers.start(Box(name, folder.parent.with_suffix(".closing")))

    monkeypatch.setattr(place.containers, "remove", remove_too_early)
    place.copies.remove(copy)
    assert _left(copy) == ""
    assert list(place.folder.iterdir()) == []


@pytest.mark.parametrize(
    ("error", "raised"),
    [(KeyboardInterrupt(), KeyboardInterrupt), (ContainerError("No."), CopyError)],
)
async def test_the_next_worker_removes_a_container_that_is_left(
    error: BaseException,
    raised: type[BaseException],
    place: Place,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A worker can be lost there, and Docker can fail."""
    copy, _ = place.copy()
    await place.works(copy, "echo words > new.txt")
    stored = place.copies.store(RUN, copy)

    def fail(name: str) -> None:
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(place.containers, "remove", fail)
        with pytest.raises(raised):
            place.copies.remove(copy)
    assert _left(copy) != ""
    assert place.copies.store(RUN, copy) == stored
    place.copies.remove(copy)
    assert _left(copy) == ""
    assert list(place.folder.iterdir()) == []


async def test_a_copy_that_is_given_up_keeps_its_folder_alone(place: Place) -> None:
    copy, folder = place.copy()
    await place.works(copy, "echo words > new.txt")
    place.copies.give_up(copy)
    assert _left(copy) == ""
    assert list(place.folder.iterdir()) == [folder.parent]


def test_a_worker_finds_out_whether_it_can_run_commands(place: Place) -> None:
    place.containers.look()
    with pytest.raises(ContainerError, match="no image"):
        Containers("no-such-image").look()


def test_a_worker_without_containers_leaves_such_a_copy_alone(place: Place) -> None:
    copy, _ = place.copy()
    asyncio.run(place.works(copy, "echo words > new.txt"))
    with pytest.raises(CopyError):
        copies_of(place.source, place.folder).store(RUN, copy)


WRITE = """
from docx import Document
from matplotlib import pyplot
from openpyxl import Workbook

document = Document()
document.add_heading("Fees", 1)
document.add_paragraph("An hour costs three euros. Für alle.")
document.save("../temp/fees.docx")
table = Workbook()
table.active.append(["hours", "euros"])
table.active.append([2, 6])
table.save("../temp/fees.xlsx")
pyplot.plot([1, 2], [3, 6])
pyplot.title("Fees")
pyplot.savefig("../temp/fees.png")
"""
READ = """
from docx import Document
from openpyxl import load_workbook

print(Document("../temp/fees.docx").paragraphs[1].text)
print(list(load_workbook("../temp/fees.xlsx").active.values))
"""


async def test_a_command_makes_a_document_a_table_and_a_chart(place: Place) -> None:
    copy, folder = place.copy()
    temp = folder.parent / "temp"
    (temp / "write.py").write_text(WRITE, encoding="utf-8")
    (temp / "read.py").write_text(READ, encoding="utf-8")
    await place.works(copy, "python ../temp/write.py")
    assert (await place.works(copy, "python ../temp/read.py")).splitlines() == [
        "An hour costs three euros. Für alle.",
        "[('hours', 'euros'), (2, 6)]",
    ]
    assert (temp / "fees.png").read_bytes().startswith(b"\x89PNG")
    # They lie beside the copy, so none of them reaches the branch.
    assert await place.works(copy, "git status --short") == ""


async def test_the_libraries_of_the_image_are_not_in_an_environment(
    place: Place,
) -> None:
    copy, _ = place.copy()
    await place.works(copy, "uv venv ../temp/venv")
    ended = await place.run(copy, "../temp/venv/bin/python -c 'import docx'")
    assert ended.code == 1
    assert "No module named 'docx'" in ended.output
