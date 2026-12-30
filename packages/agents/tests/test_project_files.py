"""An agent works with the files of its project."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.files.disk import Disk
from agent_xt_agents.shared.errors import ServerConnectionError
from agent_xt_agents.shared.parts import Parts
from agent_xt_agents.tools import project_files as tools
from agent_xt_agents.tools.surroundings import FileContent, FileInList, Surroundings
from agent_xt_agents.turns.files import FilesAtDisk, FilesAtServer
from agent_xt_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FilesListed,
    ListFiles,
    PartKept,
    PartRead,
    ProjectFile,
    ReadPart,
    ReportFile,
    SavePart,
)
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.texts import MAX_TEXT

WHEN = datetime(2026, 12, 29, tzinfo=UTC)
LARGE = b"a" * FILE_PART + b"b" * FILE_PART + b"end"


class Kept:
    """The files of a project in the memory of the test."""

    def __init__(self) -> None:
        self.files: dict[str, list[bytes]] = {}

    async def newest(self) -> tuple[list[FileInList], int]:
        found = [
            FileInList(name, len(all_of_it), len(all_of_it[-1]), WHEN, None)
            for name, all_of_it in self.files.items()
        ]
        return found, 0

    async def read(self, name: str, version: int | None) -> FileContent:
        if name not in self.files:
            raise ToolFailed(f"The project has no file {name}.")
        found = version or len(self.files[name])
        return FileContent(name, found, self.files[name][found - 1])

    async def save(self, name: str, content: bytes) -> int:
        self.files.setdefault(name, []).append(content)
        return len(self.files[name])


@dataclass
class Context:
    """All that the tools take from the context of a call."""

    deps: Surroundings


@pytest.fixture
def kept() -> Kept:
    return Kept()


@pytest.fixture
def parts(tmp_path: Path) -> Parts:
    (tmp_path / "working-copy" / ".git").mkdir(parents=True)
    parts = Parts(tmp_path)
    parts.make()
    return parts


@pytest.fixture
def context(kept: Kept, parts: Parts) -> Any:
    no_tree: Any = None
    return Context(Surroundings(parts, no_tree, files=kept))


async def test_a_text_is_saved_listed_and_read(context: Any, kept: Kept) -> None:
    assert await tools.list_project_files(context) == "The project has no files."
    for text in ("one\ntwo\n", "one\r\ntwo\r\nthree"):
        said = await tools.save_text(context, "notes.md", text)
    assert said == "notes.md was saved to the files of the project as version 2."
    assert await tools.list_project_files(context) == (
        "notes.md (version 2, 15 bytes, text/markdown, saved 2026-12-29 by a person)"
    )
    read = tools.read_project_file
    assert await read(context, "notes.md") == "1\tone\n2\ttwo\n3\tthree"
    assert await read(context, "notes.md", 2, 1) == (
        "2\ttwo\n[The file goes on at line 3. It has 3 lines.]"
    )
    assert await read(context, "notes.md", version=1) == "1\tone\n2\ttwo"
    kept.files["scan.pdf"] = [b"\xff\xfe"]
    said = await read(context, "scan.pdf")
    assert said.startswith("scan.pdf is no text file. Its kind is application/pdf")


async def test_a_long_list_is_cut(context: Any, kept: Kept) -> None:
    kept.files = {f"file-{number}.txt": [b"a"] for number in range(400)}
    said = await tools.list_project_files(context)
    assert len(said) <= MAX_TEXT
    *names, last = said.splitlines()
    assert last == f"[{400 - len(names)} more are not shown.]"


async def test_a_file_goes_from_the_workplace_to_the_project_and_back(
    context: Any, kept: Kept, parts: Parts
) -> None:
    (parts.working_copy / "out").mkdir()
    (parts.working_copy / "out" / "fees.xlsx").write_bytes(b"\x00\xff")
    (parts.temp / "chart 1.png").write_bytes(b"png")
    await tools.save_result(context, "out/fees.xlsx")
    await tools.save_result(context, "chart 1.png", "chart.png", "temp")
    assert kept.files == {"fees.xlsx": [b"\x00\xff"], "chart.png": [b"png"]}
    kept.files["fees.xlsx"].append(b"new")
    said = await tools.fetch_project_file(context, "fees.xlsx")
    assert said == "fees.xlsx, version 2, lies in the part temp now. It has 3 bytes."
    assert (parts.temp / "fees.xlsx").read_bytes() == b"new"
    await tools.fetch_project_file(context, "fees.xlsx", 1)
    assert (parts.temp / "fees.xlsx").read_bytes() == b"\x00\xff"


@pytest.mark.parametrize(
    ("call", "said"),
    [
        (lambda c: tools.save_text(c, "two words.md", "a"), "one word with an ending"),
        (lambda c: tools.save_text(c, "../a.md", "a"), "one word with an ending"),
        (lambda c: tools.save_text(c, "a.md", " "), "The text is empty."),
        (lambda c: tools.save_text(c, "a.md", "\ud800"), "not valid"),
        (lambda c: tools.save_result(c, "gone.md"), "There is no file gone.md."),
        (lambda c: tools.save_result(c, "temp/a.md"), "a.md. Name the part with place"),
        (lambda c: tools.save_result(c, "../a.md"), "outside the working directory"),
        (lambda c: tools.save_result(c, "Makefile"), "one word with an ending"),
        (lambda c: tools.save_result(c, "."), "one word with an ending"),
        (lambda c: tools.save_result(c, ".git/config", "a.txt"), "belongs to Git"),
        (lambda c: tools.save_result(c, "large.bin"), "more than 0 megabytes"),
        (lambda c: tools.save_result(c, "key.txt"), "the credential for the remote"),
        (lambda c: tools.read_project_file(c, "a.md"), "has no file a.md"),
        (lambda c: tools.read_project_file(c, "b.md", 0), "counted from 1"),
        (lambda c: tools.read_project_file(c, "b.md", 9), "There is no line 9."),
        (lambda c: tools.read_project_file(c, "b.md", version=0), "from 1"),
        (lambda c: tools.fetch_project_file(c, "b.md", 0), "from 1"),
    ],
)
async def test_what_does_not_fit_is_refused(
    call: Callable[[Any], Any],
    said: str,
    context: Any,
    kept: Kept,
    parts: Parts,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tools, "MAX_FILE", 100)
    kept.files["b.md"] = [b"b"]
    (parts.working_copy / ".git" / "config").write_text("a")
    (parts.working_copy / "large.bin").write_bytes(b"a" * 101)
    (parts.working_copy / "key.txt").write_text("a word: hidden")
    around = replace(context.deps, strike=lambda text: text.replace("hidden", "***"))
    with pytest.raises(ToolFailed, match=said):
        await call(Context(around))
    assert kept.files == {"b.md": [b"b"]}


async def test_an_agent_without_a_workplace_or_without_files_is_told_so(
    context: Any, tmp_path: Path
) -> None:
    only_reads = Context(replace(context.deps, works_in=tmp_path))
    for call in (
        tools.save_result(only_reads, "a.md"),  # type: ignore[arg-type]
        tools.fetch_project_file(only_reads, "a.md"),  # type: ignore[arg-type]
    ):
        with pytest.raises(ToolFailed, match="You have no workplace"):
            await call
    alone: Any = Context(replace(context.deps, files=None))
    with pytest.raises(ToolFailed, match="does not reach the files"):
        await tools.list_project_files(alone)


async def test_a_link_leads_out_of_no_part(
    context: Any, kept: Kept, parts: Parts, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside") / "secret.txt"
    outside.write_text("secret")
    kept.files["a.txt"] = [b"new"]
    try:
        os.symlink(outside, parts.temp / "a.txt")
    except OSError:
        pytest.skip("this machine makes no links")
    with pytest.raises(ToolFailed, match="outside"):
        await tools.save_result(context, "a.txt", place="temp")
    with pytest.raises(ToolFailed, match="outside"):
        await tools.fetch_project_file(context, "a.txt")
    assert outside.read_text() == "secret"


class Server:
    """Keeps the parts of one file, as the server does."""

    def __init__(self, refuses: str | None = None) -> None:
        self.parts: list[bytes] = []
        self.asked: list[tuple[int | None, int]] = []
        self._refuses = refuses
        self.version = 1

    async def save_part(self, request: SavePart) -> PartKept | FileSaved | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        self.parts.append(request.content)
        whole = sum(map(len, self.parts)) == request.size
        return FileSaved(version=self.version) if whole else PartKept()

    async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        return FileSaved(version=request.version)

    async def list_files(self, request: ListFiles) -> FilesListed | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        return FilesListed(files=(self._file(),), left_out=2)

    async def read_part(self, request: ReadPart) -> PartRead | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        self.asked.append((request.version, request.number))
        return PartRead(file=self._file(), content=self.parts[request.number - 1])

    def _file(self) -> ProjectFile:
        size = sum(map(len, self.parts))
        return ProjectFile(
            name="a.bin", version=self.version, size=size, saved_at=WHEN, thread="Count"
        )


async def test_a_file_travels_to_the_server_and_back_in_parts() -> None:
    server = Server()
    files = FilesAtServer(server, uuid4(), 1)
    assert await files.save("a.bin", LARGE) == 1
    assert len(server.parts) == 3
    assert (await files.read("a.bin", None)).content == LARGE
    # What follows belongs to the version that the first part had.
    assert server.asked == [(None, 1), (1, 2), (1, 3)]
    # The next piece of the same file does not fetch it again as a whole.
    assert (await files.read("a.bin", None)).content == LARGE
    assert server.asked[3:] == [(None, 1)]
    server.version = 2
    assert (await files.read("a.bin", None)).version == 2
    assert await files.newest() == (
        [FileInList("a.bin", 2, len(LARGE), WHEN, "Count")],
        2,
    )


async def test_an_agent_hears_what_the_server_refuses(tmp_path: Path) -> None:
    server = Server("That is too much.")
    at_server = FilesAtServer(server, uuid4(), 1)
    at_disk = FilesAtDisk(Disk(tmp_path), "parking", uuid4(), at_server)
    for files in (at_server, at_disk):
        with pytest.raises(ToolFailed, match="too much"):
            await files.save("a.bin", b"a")
        with pytest.raises(ToolFailed, match="too much"):
            await files.newest()
    with pytest.raises(ToolFailed, match="too much"):
        await at_server.read("a.bin", None)
    with pytest.raises(ToolFailed, match="has no file"):
        await at_server.read("../a.bin", None)
    with pytest.raises(ToolFailed, match="has no file"):
        await at_disk.read("a.bin", None)


async def test_a_server_that_never_confirms_the_whole_file_is_an_error() -> None:
    server = Server()
    server.parts = [b"more than was sent"]
    with pytest.raises(ServerConnectionError):
        await FilesAtServer(server, uuid4(), 1).save("a.bin", b"a")


async def test_the_disk_says_what_it_has_and_the_server_from_whom(
    tmp_path: Path,
) -> None:
    project_id = uuid4()
    files = FilesAtDisk(
        Disk(tmp_path), "parking", project_id, FilesAtServer(Server(), uuid4(), 1)
    )
    assert await files.save("a.bin", b"a") == 1
    (tmp_path / "parking" / "paper.txt").write_text("words")
    found, left_out = await files.newest()
    assert [(one.name, one.thread) for one in found] == [
        ("a.bin", "Count"),
        ("paper.txt", None),
    ]
    assert left_out == 0
    assert (await files.read("paper.txt", None)).content == b"words"
