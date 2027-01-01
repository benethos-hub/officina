"""The files of a project in a folder of the machine."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.files import (
    MAX_FILE,
    FileSaved,
    FileSide,
    FilesListed,
    ListFiles,
    RemovedResult,
    ReportFile,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_worker.files.disk import (
    Disk,
    DiskError,
    FileOnDisk,
    FilesOnDisk,
)
from benethos_officina_worker.shared.errors import ServerConnectionError, TurnOverError
from benethos_officina_worker.tools.saving import save_whole
from benethos_officina_worker.tools.surroundings import (
    FileInList,
    Listed,
    NewVersion,
    Surroundings,
)
from benethos_officina_worker.turns.files import (
    FilesAtDisk,
    FilesAtServer,
    on_disk,
    save_on_disk,
)

PROJECT = uuid4()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / f"parking_{PROJECT}"


@pytest.fixture
def files(tmp_path: Path, folder: Path) -> FilesOnDisk:
    return Disk(tmp_path).of(folder.name, PROJECT)


def _names(folder: Path) -> list[str]:
    return sorted(one.name for one in folder.iterdir())


def _seen(files: FilesOnDisk) -> list[tuple[str, int, int]]:
    return [(one.name, one.version, one.size) for one in files.newest()]


def test_each_version_has_a_name_that_a_person_can_read(
    files: FilesOnDisk, folder: Path
) -> None:
    assert files.newest() == []
    assert [files.save("fees.csv", text) for text in (b"1", b"22", b"333")] == [1, 2, 3]
    assert files.save("a.tar.gz", b"") == 1
    assert files.save("a.tar.gz", b"a") == 2
    assert _names(folder) == [
        "a.tar (2).gz",
        "a.tar.gz",
        "fees (2).csv",
        "fees (3).csv",
        "fees.csv",
    ]
    assert _seen(files) == [("a.tar.gz", 2, 1), ("fees.csv", 3, 3)]
    assert (files.read("fees.csv"), files.read("fees.csv", 1)) == (
        (3, b"333"),
        (1, b"1"),
    )


def test_a_file_that_a_person_puts_there_is_one_of_the_project(
    files: FilesOnDisk, folder: Path
) -> None:
    (folder / "tariffs.pdf").write_bytes(b"paper")
    # None of these has a name of a file of a project.
    for name in ("no ending", "my notes.txt", "fees (1).csv", ".hidden.txt", "ä.txt"):
        (folder / name).write_bytes(b"a")
    (folder / "folder.txt").mkdir()
    assert _seen(files) == [("tariffs.pdf", 1, 5)]
    assert files.read("tariffs.pdf") == (1, b"paper")
    assert files.save("tariffs.pdf", b"new") == 2


def test_the_folder_of_a_project_is_found_by_its_id(tmp_path: Path) -> None:
    disk = Disk(tmp_path)
    disk.of(f"parking_{PROJECT}", PROJECT).save("a.txt", b"a")
    assert _seen(disk.of(f"lots_{PROJECT}", PROJECT)) == [("a.txt", 1, 1)]
    other = uuid4()
    assert _seen(disk.of(f"parking_{other}", other)) == []
    assert _names(tmp_path) == sorted([f"parking_{PROJECT}", f"parking_{other}"])


@pytest.mark.parametrize(
    "name",
    [
        "../out.txt",
        "..\\out.txt",
        "/out.txt",
        "a/b.txt",
        "C:out.txt",
        "..",
        "...",
        ".",
        "",
        "a.txt.",
        "a.txt ",
        "a .txt",
        "a",
        "con.txt",
        "NUL.txt",
        "com1.txt",
        "a.txt:stream",
        "a\0.txt",
        "a (2).txt",
    ],
)
def test_a_name_leads_to_no_other_place(
    name: str, files: FilesOnDisk, folder: Path, tmp_path: Path
) -> None:
    (tmp_path / "out.txt").write_bytes(b"outside")
    with pytest.raises(DiskError, match="not one word with an ending"):
        files.save(name, b"a")
    with pytest.raises(DiskError, match="has no file"):
        files.read(name)
    assert _names(folder) == []
    assert _names(tmp_path) == sorted([folder.name, "out.txt"])


def test_a_link_is_no_file_of_the_project(
    files: FilesOnDisk, folder: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"outside")
    try:
        (folder / "secret.txt").symlink_to(outside / "secret.txt")
        other = uuid4()
        (tmp_path / f"linked_{other}").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this machine lets nobody make a link")
    assert files.newest() == []
    with pytest.raises(DiskError, match="has no file"):
        files.read("secret.txt")
    # The next version takes another name and does not write through the link.
    assert files.save("secret.txt", b"new") == 2
    assert (outside / "secret.txt").read_bytes() == b"outside"
    # A link in place of the folder of a project is not taken either.
    with pytest.raises(DiskError, match="A link lies"):
        Disk(tmp_path).of(f"linked_{other}", other).save("a.txt", b"a")
    assert _names(outside) == ["secret.txt"]


def test_names_that_differ_in_the_size_of_letters_alone_are_refused(
    files: FilesOnDisk, folder: Path
) -> None:
    files.save("Fees.csv", b"a")
    with pytest.raises(DiskError, match=r"has the file Fees\.csv"):
        files.save("fees.CSV", b"b")
    assert _names(folder) == ["Fees.csv"]


def test_workers_that_save_at_once_get_numbers_of_their_own(
    files: FilesOnDisk, folder: Path
) -> None:
    with ThreadPoolExecutor(8) as pool:
        numbers = pool.map(lambda n: files.save("a.txt", bytes([n])), range(24))
    assert sorted(numbers) == list(range(1, 25))
    assert len(_names(folder)) == 24
    assert {files.read("a.txt", n)[1] for n in range(1, 25)} == {
        bytes([n]) for n in range(24)
    }


def test_what_a_lost_worker_left_goes_after_a_while(
    files: FilesOnDisk, folder: Path
) -> None:
    old, new = folder / ".saving-old", folder / ".saving-new"
    for one in (old, new):
        one.write_bytes(b"half")
    before = time.time() - 4000
    os.utime(old, (before, before))
    assert files.newest() == []
    files.save("a.txt", b"a")
    assert _names(folder) == [".saving-new", "a.txt"]


def test_what_cannot_be_read_is_said(
    files: FilesOnDisk, folder: Path, tmp_path: Path
) -> None:
    with pytest.raises(DiskError, match=r"has no file a\.txt"):
        files.read("a.txt")
    files.save("a.txt", b"a")
    with pytest.raises(DiskError, match=r"no version 2 of file a\.txt"):
        files.read("a.txt", 2)
    with (folder / "large.zip").open("wb") as large:
        large.truncate(MAX_FILE + 1)
    with pytest.raises(DiskError, match="more than 20 megabytes"):
        files.read("large.zip")
    with pytest.raises(DiskError, match="cannot be used") as failed:
        Disk(tmp_path / "gone").of(folder.name, PROJECT)
    assert str(tmp_path) not in str(failed.value)


class _Server:
    def __init__(self, answer: FileSaved | NotAllowed | None) -> None:
        self.reported: list[ReportFile] = []
        self._answer = answer

    async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
        self.reported.append(request)
        if self._answer is None:
            raise TurnOverError
        return self._answer


async def test_a_saved_file_is_reported(files: FilesOnDisk) -> None:
    agent_id: UUID = uuid4()
    files.save("a.txt", b"a")
    server = _Server(FileSaved(version=2))
    new = NewVersion("a.txt", b"abc", from_workplace=True, copy_of="docs/a.txt")
    assert await save_on_disk(files, server, agent_id, 3, new) == 2
    assert server.reported == [
        ReportFile(
            agent_id=agent_id,
            turn=3,
            name="a.txt",
            version=2,
            size=3,
            from_workplace=True,
            copy_of="docs/a.txt",
        )
    ]
    assert files.read("a.txt") == (2, b"abc")


async def test_a_file_that_the_server_does_not_take_is_removed(
    files: FilesOnDisk, folder: Path
) -> None:
    with pytest.raises(DiskError, match="too much"):
        refuses = _Server(NotAllowed(reason="That is too much."))
        await save_on_disk(files, refuses, uuid4(), 1, NewVersion("a.txt", b"a"))
    gone = _Server(None)
    with pytest.raises(TurnOverError):
        await save_on_disk(files, gone, uuid4(), 1, NewVersion("a.txt", b"a"))
    assert _names(folder) == []


async def test_a_file_is_saved_anew_after_a_report_that_did_not_arrive(
    files: FilesOnDisk, folder: Path
) -> None:
    class Away(_Server):
        async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
            raise ServerConnectionError("away")

    new = NewVersion("a.txt", b"abc", made_from=0)
    with pytest.raises(ServerConnectionError):
        await save_on_disk(files, Away(None), uuid4(), 1, new)
    assert _names(folder) == []
    server = _Server(FileSaved(version=1))
    assert await save_on_disk(files, server, uuid4(), 1, new) == 1
    assert [one.version for one in server.reported] == [1]


async def test_a_file_is_removed_when_the_turn_is_cancelled_during_the_report(
    files: FilesOnDisk, folder: Path
) -> None:
    asked = asyncio.Event()

    class Slow(_Server):
        async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
            asked.set()
            await asyncio.Event().wait()
            raise AssertionError

    saving = asyncio.create_task(
        save_on_disk(files, Slow(None), uuid4(), 1, NewVersion("a.txt", b"a"))
    )
    await asked.wait()
    saving.cancel()
    with pytest.raises(asyncio.CancelledError):
        await saving
    assert _names(folder) == []


async def test_a_file_is_removed_when_the_turn_is_cancelled_during_the_write(
    files: FilesOnDisk, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writing, go_on, saved = threading.Event(), threading.Event(), threading.Event()
    save = files.save

    def slow(name: str, content: bytes, made_from: int | None = None) -> int:
        writing.set()
        assert go_on.wait(10)
        version = save(name, content, made_from)
        saved.set()
        return version

    monkeypatch.setattr(files, "save", slow)
    server = _Server(FileSaved(version=1))
    saving = asyncio.create_task(
        save_on_disk(files, server, uuid4(), 1, NewVersion("a.txt", b"a"))
    )
    await asyncio.to_thread(writing.wait, 10)
    saving.cancel()
    await asyncio.sleep(0)
    go_on.set()
    with pytest.raises(asyncio.CancelledError):
        await saving
    assert await asyncio.to_thread(saved.wait, 10)
    assert _names(folder) == []
    assert server.reported == []


@pytest.mark.parametrize(("left_out", "given"), [(10, 0), (4, 6)])
def test_what_the_server_left_out_of_its_list_is_nobodys_attachment(
    left_out: int, given: int
) -> None:
    when = datetime(2026, 12, 30, tzinfo=UTC)
    found = [FileOnDisk(f"f{number}.txt", 1, 1, when) for number in range(510)]
    named = tuple(
        FileInList(one.name, 1, 1, when, "Count", False) for one in found[:500]
    )
    listed = on_disk(found, Listed(named, results_left_out=left_out))
    assert [one.side for one in listed.files] == [FileSide.RESULTS] * 500
    assert listed.results_left_out == 10 - given
    assert listed.attachments_left_out == given


def test_a_file_beside_a_whole_list_is_an_attachment() -> None:
    when = datetime(2026, 12, 30, tzinfo=UTC)
    listed = on_disk([FileOnDisk("mine.txt", 1, 1, when)], Listed(()))
    assert [one.side for one in listed.files] == [FileSide.ATTACHMENTS]


class _AfterRemoval(_Server):
    """The person removed version 1 of a result, so the list has no file."""

    def __init__(self, *removed: RemovedResult) -> None:
        super().__init__(FileSaved(version=2))
        self.removed = removed

    async def list_files(self, request: ListFiles) -> FilesListed:
        return FilesListed(files=(), removed=self.removed)


def _on_a_disk(folder: Path, server: _Server) -> tuple[FilesAtDisk, Any]:
    at_server = FilesAtServer(server, uuid4(), 1, ())  # type: ignore[arg-type]
    files = FilesAtDisk(Disk(folder), "parking", uuid4(), at_server)
    context = Mock(deps=Surroundings(None, Mock(), files=files))
    return files, context


async def test_a_removed_result_is_saved_again_under_its_name(tmp_path: Path) -> None:
    server = _AfterRemoval(RemovedResult(name="fees.csv", version=1))
    files, context = _on_a_disk(tmp_path, server)
    (tmp_path / "parking").mkdir(exist_ok=True)
    (tmp_path / "parking" / "fees.csv").write_bytes(b"old")
    assert (await files.listed()).files == ()
    assert await files.newest("fees.csv") is None
    said = await save_whole(context, NewVersion("fees.csv", b"new"))
    assert said == "fees.csv was saved to the files of the project as version 2."
    assert (tmp_path / "parking" / "fees (2).csv").read_bytes() == b"new"


async def test_what_is_left_of_a_removed_result_is_not_read(tmp_path: Path) -> None:
    server = _AfterRemoval(RemovedResult(name="fees.csv", version=1))
    files, _ = _on_a_disk(tmp_path, server)
    (tmp_path / "parking").mkdir(exist_ok=True)
    (tmp_path / "parking" / "fees.csv").write_bytes(b"old")
    for version in (None, 1):
        with pytest.raises(ToolFailed, match=r"has no file fees\.csv"):
            await files.read("fees.csv", version)
    # A person puts a newer file there. The removed version stays removed.
    (tmp_path / "parking" / "fees (2).csv").write_bytes(b"of a person")
    assert (await files.read("fees.csv", None)).content == b"of a person"
    with pytest.raises(ToolFailed, match=r"has no file fees\.csv"):
        await files.read("fees.csv", 1)


async def test_the_file_of_a_person_keeps_its_name(tmp_path: Path) -> None:
    # A person put a newer file there than the result that was removed.
    server = _AfterRemoval(RemovedResult(name="fees.csv", version=1))
    files, context = _on_a_disk(tmp_path, server)
    (tmp_path / "parking").mkdir(exist_ok=True)
    (tmp_path / "parking" / "fees.csv").write_bytes(b"old")
    (tmp_path / "parking" / "fees (2).csv").write_bytes(b"of a person")
    (listed,) = (await files.listed()).files
    assert listed.side == FileSide.ATTACHMENTS
    with pytest.raises(ToolFailed, match="only the coordinator"):
        await save_whole(context, NewVersion("fees.csv", b"new"))
    assert server.reported == []
