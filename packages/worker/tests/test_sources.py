"""An agent reads public source code behind a link of its project."""

from __future__ import annotations

import asyncio
import io
import os
import subprocess
import tarfile
from collections.abc import Awaitable, Callable, Collection
from pathlib import Path
from typing import IO, Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_worker.copies import sources
from benethos_officina_worker.copies.sources import SourceError, Sources
from benethos_officina_worker.shared.containers import ContainerError, Containers
from benethos_officina_worker.shared.folders import FolderError, Source
from benethos_officina_worker.turns.sources import SourcesOfAgent

# It lies in no private network. No test connects to it.
ADDRESS = "https://93.184.215.14/parking"
WHERE = "93.184.215.14:443:93.184.215.14"
PROJECT = uuid4()
COMMIT = "4f1c22ab90de5b7733aa4f1c22ab90de5b7733aa"


def _packed(*entries: tuple[str, bytes | str]) -> bytes:
    """Pack files. An entry with a text in place of bytes is a link to that path."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as packed:
        for name, content in entries:
            info = tarfile.TarInfo(name)
            if isinstance(content, str):
                info.type, info.linkname = tarfile.SYMTYPE, content
                packed.addfile(info)
            else:
                info.size = len(content)
                packed.addfile(info, io.BytesIO(content))
    return out.getvalue()


class Fetches:
    """Stands in for the containers and writes a commit and an archive."""

    def __init__(
        self, archive: bytes = b"", code: int = 0, commit: str = COMMIT
    ) -> None:
        self.written = f"{commit}\n".encode() + archive
        self.code = code
        self.asked: list[tuple[str, ...]] = []

    def fetch(
        self, target: IO[bytes], most_bytes: int, within: float, *arguments: str
    ) -> int:
        self.asked.append(arguments[4:])
        if self.code < 0:
            raise ContainerError("The program wrote too much.")
        target.write(self.written)
        return self.code


def _sources(folder: Path, fetches: Any) -> Sources:
    return Sources(folder, fetches)


def test_the_files_come_out_and_nothing_else(tmp_path: Path) -> None:
    fetches = Fetches(_packed(("./src/a.py", b"one"), ("./out", "/etc/passwd")))
    kept = _sources(tmp_path, fetches)
    copy = kept.fetch(PROJECT, ADDRESS, WHERE)
    assert (copy.path / "src" / "a.py").read_bytes() == b"one"
    assert [one.name for one in copy.path.iterdir()] == ["src"]
    assert fetches.asked == [(ADDRESS, WHERE, "100000000", "20000")]
    assert kept.fresh(PROJECT, ADDRESS) == copy
    # Another project and another address have copies of their own.
    assert kept.fresh(uuid4(), ADDRESS) is None
    assert kept.fresh(PROJECT, f"{ADDRESS}s") is None


@pytest.mark.parametrize(
    ("line", "heard"),
    # Git knows two lengths. An empty repository has no commit.
    [(COMMIT, "4f1c22ab90de"), ("9" * 64, "9" * 12), ("", None)],
)
def test_a_copy_keeps_its_commit(tmp_path: Path, line: str, heard: str | None) -> None:
    kept = _sources(tmp_path, Fetches(_packed(("a.py", b"one")), commit=line))
    copy = kept.fetch(PROJECT, ADDRESS, WHERE)
    assert copy.commit == heard
    assert (copy.path / "a.py").read_bytes() == b"one"
    assert kept.fresh(PROJECT, ADDRESS) == copy


def test_a_copy_of_an_earlier_worker_is_read_without_a_commit(tmp_path: Path) -> None:
    kept = _sources(tmp_path, Fetches(_packed(("a.py", b"one"))))
    made = kept.fetch(PROJECT, ADDRESS, WHERE).path
    # Its name was the time alone.
    older = made.rename(made.with_name(made.name.split("-")[0]))
    assert kept.fresh(PROJECT, ADDRESS) == Source(older, None)
    newer = kept.fetch(PROJECT, ADDRESS, WHERE)
    assert kept.fresh(PROJECT, ADDRESS) == newer


def test_a_file_outside_of_the_folder_is_refused(tmp_path: Path) -> None:
    kept = _sources(tmp_path, Fetches(_packed(("../../a.py", b"one"))))
    with pytest.raises(SourceError, match="could not be stored"):
        kept.fetch(PROJECT, ADDRESS, WHERE)
    assert kept.fresh(PROJECT, ADDRESS) is None
    assert not [one for one in tmp_path.rglob("*") if one.is_file()]


def test_a_copy_is_fetched_again_after_a_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = _sources(tmp_path, Fetches(_packed(("a.py", b"one"))))
    first = kept.fetch(PROJECT, ADDRESS, WHERE)
    monkeypatch.setattr(sources, "FRESH", 0)
    assert kept.fresh(PROJECT, ADDRESS) is None
    second = kept.fetch(PROJECT, ADDRESS, WHERE)
    # An agent may be reading the older one.
    assert first.path.is_dir()
    monkeypatch.setattr(sources, "_KEPT", 0)
    third = kept.fetch(PROJECT, ADDRESS, WHERE)
    assert not first.path.exists()
    assert not second.path.exists()
    assert third.path.parent == first.path.parent


@pytest.mark.parametrize(
    ("code", "said"),
    [
        (10, "no Git repository that is open to everybody"),
        (11, "more than 100 megabytes or more than 20000 files"),
        (124, "within 120 seconds"),
        (1, "could not be packed"),
        (-1, "wrote too much"),
    ],
)
def test_an_agent_hears_why_nothing_came(tmp_path: Path, code: int, said: str) -> None:
    with pytest.raises(SourceError, match=said):
        _sources(tmp_path, Fetches(code=code)).fetch(PROJECT, ADDRESS, WHERE)


def test_too_many_files_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "MOST_FILES", 1)
    kept = _sources(tmp_path, Fetches(_packed(("a", b"1"), ("b", b"2"))))
    with pytest.raises(SourceError, match="more than 1 files"):
        kept.fetch(PROJECT, ADDRESS, WHERE)
    assert kept.fresh(PROJECT, ADDRESS) is None


def test_a_worker_without_containers_fetches_nothing(tmp_path: Path) -> None:
    for folder, containers in ((None, None), (tmp_path, None)):
        with pytest.raises(SourceError, match="cannot fetch"):
            Sources(folder, containers).fetch(PROJECT, ADDRESS, WHERE)
    assert Sources(None, None).fresh(PROJECT, ADDRESS) is None


def _of_agent(
    kept: Sources, *links: ProjectLink, project_id: UUID = PROJECT
) -> SourcesOfAgent:
    async def find() -> Collection[ProjectLink]:
        return links

    return SourcesOfAgent(kept, project_id, find)


async def test_an_agent_names_a_link(tmp_path: Path) -> None:
    fetches = Fetches(_packed(("a.py", b"one")))
    link = ProjectLink(name="parking", address=f"{ADDRESS}/")
    mine = _of_agent(_sources(tmp_path, fetches), link)
    assert await mine.of("other") is None
    one, two = await asyncio.gather(mine.of("parking"), mine.of("parking"))
    assert one == two
    assert one is not None
    assert (one.path / "a.py").is_file()
    assert [asked[:2] for asked in fetches.asked] == [(ADDRESS, WHERE)]


@pytest.mark.parametrize(
    ("second", "said"),
    [("2606:4700::1", None), ("10.0.0.7", "private/internal"), ("::1", "private")],
)
async def test_each_address_of_a_host_is_looked_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second: str, said: str | None
) -> None:
    # The host leads to the other address only the second time.
    answers = [["93.184.215.14"], ["93.184.215.14", second]]

    async def find(name: str) -> list[str]:
        return answers.pop(0)

    monkeypatch.setattr("pydantic_ai._ssrf.resolve_hostname", find)
    fetches = Fetches(_packed(("a.py", b"one")))
    link = ProjectLink(name="parking", address="https://git.example/parking")
    mine = _of_agent(_sources(tmp_path, fetches), link)
    if said is None:
        assert await mine.of("parking") is not None
        where = f"git.example:443:93.184.215.14,[{second}]"
        assert [asked[1] for asked in fetches.asked] == [where]
    else:
        with pytest.raises(FolderError, match=said):
            await mine.of("parking")
        assert not fetches.asked


@pytest.mark.parametrize(
    ("address", "inside", "said"),
    [
        ("http://127.0.0.1/parking", False, "private/internal"),
        ("http://169.254.169.254/parking", True, "cloud metadata"),
    ],
)
async def test_an_address_that_leads_inside_is_not_asked(
    tmp_path: Path, address: str, inside: bool, said: str
) -> None:
    fetches = Fetches()
    link = ProjectLink(name="parking", address=address, inside=inside)
    with pytest.raises(FolderError, match=said):
        await _of_agent(_sources(tmp_path, fetches), link).of("parking")
    assert not fetches.asked


@pytest.fixture
def host_for_containers(sandbox_image: str) -> str:
    """The address at which a container reaches this machine."""
    form = "{{(index .IPAM.Config 0).Gateway}}"
    done = subprocess.run(
        ["docker", "network", "inspect", "bridge", "--format", form],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _fill(remote: Any, folder: Path) -> str:
    """Put files into a repository and return the beginning of its commit."""

    def git(*arguments: str) -> str:
        name = ("-c", "user.name=One", "-c", "user.email=one@example.org")
        words = ["git", *name, *arguments]
        return subprocess.check_output(words, cwd=folder, text=True)

    folder.mkdir()
    git("init", "--quiet", "--initial-branch=main")
    (folder / "src").mkdir()
    (folder / "src" / "fees.py").write_text("FEE = 3\n")
    os.symlink("/etc/passwd", folder / "link")
    git("add", ".")
    git("commit", "--quiet", "--message=Add the fees")
    remote.take(folder, "main")
    return git("rev-parse", "HEAD")[:12]


@pytest.mark.example_config
class TestInARun:
    """A whole run with an agent of the example of the repository."""

    async def test_a_reader_opens_the_source_code_behind_a_link(
        self,
        open_line: Callable[..., Awaitable[Any]],
        run_worker: Callable[..., Any],
        git_remote_at: Callable[..., Any],
        containers: Containers,
        host_for_containers: str,
        tmp_path: Path,
    ) -> None:
        returned: list[str] = []

        def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            parts = messages[-1].parts
            returns = [str(p.content) for p in parts if isinstance(p, ToolReturnPart)]
            if returns:
                returned.extend(returns)
                return ModelResponse([TextPart("Done.")])
            return ModelResponse(
                [
                    ToolCallPart("list_folder", {"place": "parking"}),
                    ToolCallPart(
                        "read_file", {"path": "src/fees.py", "place": "parking"}
                    ),
                    ToolCallPart("read_file", {"path": "link", "place": "parking"}),
                ]
            )

        with git_remote_at(host_for_containers, public=True) as remote:
            commit = _fill(remote, tmp_path / "source")
            # The server knows the repository under the longer address alone.
            address = remote.address.removesuffix(".git")
            link = {"name": "parking", "address": address, "inside": True}
            line = await open_line(name="fees", links=[link])
            await line.enter("Read.", "reader")
            async with run_worker(
                answer, tmp_path, copies=tmp_path / "copies", containers=containers
            ):
                assert await line.ended() == ["finished"]
        marks, said = zip(*(one.split("\n", 1) for one in returned), strict=True)
        source = f"from outside, from the commit {commit} behind the link parking"
        assert all(source in one for one in marks)
        # A link of the repository is a file that holds the path, and leads nowhere.
        assert said == (
            "link (11 bytes)\nsrc/",
            "1\tFEE = 3",
            "1\t/etc/passwd",
        )


@pytest.mark.parametrize(
    ("limit", "public", "said"),
    [
        (100_000_000, False, "open to everybody"),
        (3, True, "more than 0 megabytes"),
    ],
)
def test_git_refuses_in_the_container(
    git_remote_at: Callable[..., Any],
    sandbox_image: str,
    host_for_containers: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    limit: int,
    public: bool,
    said: str,
) -> None:
    monkeypatch.setattr(sources, "MOST_BYTES", limit)
    kept = Sources(tmp_path / "copies", Containers(sandbox_image))
    with git_remote_at(host_for_containers, public=public) as remote:
        _fill(remote, tmp_path / "source")
        with pytest.raises(SourceError, match=said):
            host, port = remote.host.split(":")
            kept.fetch(PROJECT, remote.address, f"{host}:{port}:{host}")
        # Nobody signed in, and Git was asked for a name.
        assert remote.signed_in == 0 or public
        assert public or remote.refused > 0
