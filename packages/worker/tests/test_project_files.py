"""An agent works with the files of its project."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import docx
import openpyxl
import pytest
from PIL import Image
from pydantic_ai import Agent, FunctionToolset
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FileSide,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    PartRead,
    ProjectFile,
    ReadPart,
    ReportFile,
    SavePart,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Step, StepStored
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_worker.files.disk import Disk
from benethos_officina_worker.reading.program import texts
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.containers import ContainerError, Containers
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools import project_files as tools
from benethos_officina_worker.tools.encodings import decoded
from benethos_officina_worker.tools.striking import Struck
from benethos_officina_worker.tools.surroundings import (
    FileContent,
    FileInList,
    Listed,
    NewVersion,
    OutdatedError,
    ProjectFiles,
    Surroundings,
)
from benethos_officina_worker.tools.versions import Noted, versions_in
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.files import FilesAtDisk, FilesAtServer
from given_messages import given

WHEN = datetime(2026, 12, 29, tzinfo=UTC)
LARGE = b"a" * FILE_PART + b"b" * FILE_PART + b"end"


class Kept:
    """The files of a project in the memory of the test."""

    def __init__(self) -> None:
        self.files: dict[str, list[bytes]] = {}
        # What others save while the agent works, each before a save of the agent.
        self.others: list[bytes] = []
        # Of which file in the repository the newest version of each one is a copy.
        self.copies: dict[str, str | None] = {}
        # The names of those that lay in the workplace, in the order of their saves.
        self.from_workplace: list[str] = []
        # The names of those that go among the attachments, in the same order.
        self.attachments: list[str] = []
        # What the list says of every file.
        self.thread: str | None = None
        self.side = FileSide.RESULTS
        self.saved_at = WHEN
        # Why the server takes no file, and whether one goes with the next save.
        self.refuses: str | None = None
        self.goes = False

    async def listed(self) -> Listed:
        found = (
            FileInList(
                name,
                len(all_of_it),
                len(all_of_it[-1]),
                WHEN,
                self.thread,
                side=self.side,
                copy_of=self.copies.get(name),
            )
            for name, all_of_it in self.files.items()
        )
        return Listed(tuple(found))

    async def newest(self, name: str) -> FileInList | None:
        listed = await self.listed()
        return next((one for one in listed.files if one.name == name), None)

    async def read(self, name: str, version: int | None) -> FileContent:
        if name not in self.files:
            raise ToolFailed(f"The project has no file {name}.")
        found = version or len(self.files[name])
        return FileContent(name, found, self.files[name][found - 1])

    async def save(self, new: NewVersion) -> int:
        if self.refuses is not None:
            raise ToolFailed(self.refuses)
        if self.goes:
            del self.files[new.name]
            self.goes = False
        if self.others:
            self.files.setdefault(new.name, []).append(self.others.pop(0))
        if new.made_from not in (None, len(self.files.get(new.name, []))):
            raise OutdatedError(new.name)
        self.files.setdefault(new.name, []).append(new.content)
        self.copies[new.name] = new.copy_of
        if new.from_workplace:
            self.from_workplace.append(new.name)
        if new.as_attachment:
            self.attachments.append(new.name)
        return len(self.files[new.name])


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


async def _change(context: Any, name: str, passage: str, new: str = "new") -> str:
    return await tools.change_project_file(context, name, passage, new)


async def test_a_text_is_saved_listed_and_read(context: Any, kept: Kept) -> None:
    assert await tools.list_project_files(context) == (
        "The project has no attachments and no results."
    )
    for text in ("one\ntwo\n", "one\r\ntwo\r\nthree"):
        said = await tools.save_text(context, "notes.md", text)
    assert said == "notes.md was saved to the files of the project as version 2."
    assert await tools.list_project_files(context) == (
        "Results, which agents saved:\n"
        "notes.md (version 2, 15 bytes, text/markdown, saved 2026-12-29 by a person)"
    )
    read = tools.read_project_file
    assert await read(context, "notes.md") == "1\tone\n2\ttwo\n3\tthree"
    assert await read(context, "notes.md", 2, 1) == (
        "2\ttwo\n[The file goes on at line 3. It has 3 lines.]"
    )
    assert await read(context, "notes.md", version=1) == "1\tone\n2\ttwo"


def _word(*texts: str) -> bytes:
    document, written = docx.Document(), BytesIO()
    for text in texts:
        document.add_paragraph(text)
    document.save(written)
    return written.getvalue()


def _excel(*values: str) -> bytes:
    book, written = openpyxl.Workbook(), BytesIO()
    book.worksheets[0].append(values)
    book.save(written)
    return written.getvalue()


# A PDF that consists of plain characters alone.
PLAIN_PDF = b"""%PDF-1.4
1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj
2 0 obj <</Type/Pages/Kids[3 0 R]/Count 1>> endobj
3 0 obj <</Type/Page/Parent 2 0 R/MediaBox[0 0 99 99]/Contents 5 0 R
/Resources<</Font<</F 4 0 R>>>>>> endobj
4 0 obj <</Type/Font/Subtype/Type1/BaseFont/Helvetica>> endobj
5 0 obj <</Length 30>> stream
BT /F 9 Tf (The text) Tj ET
endstream endobj
trailer <</Root 1 0 R>>
startxref
0
%%EOF
"""


async def test_a_document_is_read_in_parts(
    context: Any, kept: Kept, opened_here: Any
) -> None:
    context.deps = replace(context.deps, reader=Reader(opened_here))
    read = tools.read_project_file
    # What the file holds counts, and not its name.
    kept.files = {"fees.pdf": [_word("Müller", "two", "three")]}
    kept.files["plain.docx"] = [PLAIN_PDF]
    about = "[This is the text of a Word document, without its layout.]"
    assert await read(context, "fees.pdf", 1, 2) == (
        f"{about}\n1\tMüller\n2\ttwo\n[The file goes on at line 3. It has 3 lines.]"
    )
    assert await read(context, "fees.pdf", 3) == f"{about}\n3\tthree"
    # The next part needs no second container, and a text needs none at all.
    kept.files["sign.svg"] = [b"<svg/>"]
    assert await read(context, "sign.svg") == "1\t<svg/>"
    assert opened_here.opened == 1
    with pytest.raises(ToolFailed, match="no line 4. The last line of fees.pdf is 3."):
        await read(context, "fees.pdf", 4)
    assert (await read(context, "plain.docx")).splitlines() == [
        "[This is the text of a PDF, without its layout.]",
        "1\t[Page 1 of 1]",
        "2\tThe text",
    ]
    kept.files["fees.xlsx"] = [_excel("Müller", "3 €")]
    about, *_, row = (await read(context, "fees.xlsx")).splitlines()
    assert about == "[This is the text of an Excel table, without its layout.]"
    assert "Müller" in row


async def test_a_text_in_another_encoding_is_read_and_not_changed(
    context: Any, kept: Kept
) -> None:
    kept.files["fees.csv"] = ["Müllerweg;3 €\r\nTor;4 €\r\n".encode("cp1252")]
    assert await tools.read_project_file(context, "fees.csv", 2) == (
        "[This file is not in UTF-8. It was read as Windows-1252.]\n2\tTor;4 €"
    )
    # It would lie there in another encoding afterwards.
    with pytest.raises(ToolFailed, match="fees.csv is no text in UTF-8"):
        await tools.change_project_file(context, "fees.csv", "Tor", "Gate")


@pytest.mark.parametrize(
    ("content", "name", "encoding"),
    [
        ("Höhe".encode(), "any.bin", "UTF-8"),
        ("Höhe\t3 €\r\n".encode("cp1252"), "fees.csv", "Windows-1252"),
        # Nothing but the name tells such a text from another file.
        ("Höhe".encode("cp1252"), "fees.bin", None),
        ("Höhe\x00".encode("cp1252"), "fees.csv", None),
        ("Höhe\x1b".encode("cp1252"), "fees.txt", None),
        ("Höhe\x7f".encode("cp1252"), "fees.txt", None),
        ("Höhe".encode("cp1252") + b"\x81", "fees.txt", None),
        ("Höhe".encode("utf-16"), "fees.bin", "UTF-16"),
        (b"\xfe\xff" + "Höhe".encode("utf-16-be"), "fees.csv", "UTF-16"),
        ("Höhe\x00".encode("utf-16"), "fees.csv", None),
        ("Höhe".encode("utf-16") + b"x", "fees.csv", None),
    ],
)
def test_a_text_is_told_from_other_files(
    content: bytes, name: str, encoding: str | None
) -> None:
    found = decoded(content, name)
    if encoding is None:
        assert found is None
    else:
        assert found is not None
        assert (found[0][:4], found[1]) == ("Höhe", encoding)


async def test_an_agent_is_told_that_a_document_is_longer(
    context: Any, kept: Kept, opened_here: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    context.deps = replace(context.deps, reader=Reader(opened_here))
    monkeypatch.setattr(texts.Room.__init__, "__defaults__", (8,))
    kept.files = {"fees.docx": [_word("one", "two", "three")]}
    first, *lines = (await tools.read_project_file(context, "fees.docx")).splitlines()
    assert "The document is longer than this text. An agent with a workplace" in first
    assert lines == ["1\tone", "2\ttwo", f"3\t{texts.GOES_ON}"]


class NoAnswer(Containers):
    def ask_about(self, content: bytes, *arguments: str) -> tuple[int, bytes]:
        raise ContainerError("The command docker does not run.")


async def test_a_file_that_cannot_be_read_says_why(
    context: Any, kept: Kept, opened_here: Any
) -> None:
    picture = BytesIO()
    Image.new("L", (5, 5)).save(picture, "PNG")
    kept.files = {
        "photo.txt": [picture.getvalue()],
        "old.doc": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
        "half.docx": [_word("one")[:2_000]],
    }
    for reader, name, reason in (
        (Reader(opened_here), "photo.txt", "photo.txt is a picture, and your model"),
        (Reader(opened_here), "old.doc", "old.doc is of a kind that is not read here."),
        (Reader(opened_here), "half.docx", "half.docx cannot be read. The file is dam"),
        (
            Reader(NoAnswer("no-image")),
            "old.doc",
            "old.doc could not be opened. The command docker does not run.",
        ),
        (None, "old.doc", "old.doc is no text in UTF-8, and this worker cannot"),
    ):
        context.deps = replace(context.deps, reader=reader)
        with pytest.raises(ToolFailed) as told:
            await tools.read_project_file(context, name)
        assert str(told.value).startswith(reason)


async def test_a_long_list_is_cut(context: Any, kept: Kept) -> None:
    kept.files = {f"file-{number}.txt": [b"a"] for number in range(400)}
    said = await tools.list_project_files(context)
    assert len(said) <= MAX_TEXT
    _, *names, last = said.splitlines()
    assert last == f"[{400 - len(names)} more are not shown.]"


async def test_a_file_goes_from_the_workplace_to_the_project_and_back(
    context: Any, kept: Kept, parts: Parts
) -> None:
    (parts.working_copy / "out").mkdir()
    (parts.working_copy / "out" / "fees.xlsx").write_bytes(b"\x00\xff")
    (parts.temp / "chart 1.png").write_bytes(b"png")
    await tools.save_result(context, "out/fees.xlsx")
    await tools.save_result(context, "chart 1.png", "chart.png", "temp")
    # A path as in a command names the part itself.
    await tools.save_result(context, "../temp/chart 1.png", "same.png")
    assert kept.files.pop("same.png") == [b"png"]
    assert kept.files == {"fees.xlsx": [b"\x00\xff"], "chart.png": [b"png"]}
    kept.files["fees.xlsx"].append(b"new")
    said = await tools.fetch_project_file(context, "fees.xlsx")
    assert said == "fees.xlsx, version 2, lies in the part temp now. It has 3 bytes."
    assert (parts.temp / "fees.xlsx").read_bytes() == b"new"
    await tools.fetch_project_file(context, "fees.xlsx", 1)
    assert (parts.temp / "fees.xlsx").read_bytes() == b"\x00\xff"
    # An agent in the workplace of another one has a folder of its own there.
    context.deps = replace(context.deps, temp_folder="agent-1")
    said = await tools.fetch_project_file(context, "fees.xlsx")
    assert said == (
        "fees.xlsx, version 2, lies in the folder ../temp/agent-1 now. It has 3 bytes."
    )
    assert (parts.temp / "agent-1" / "fees.xlsx").read_bytes() == b"new"
    assert (parts.temp / "fees.xlsx").read_bytes() == b"\x00\xff"


async def test_a_result_names_its_place_in_the_repository(
    context: Any, kept: Kept, parts: Parts
) -> None:
    asked: list[tuple[str, int]] = []

    def in_repository(path: str, size: int) -> bool:
        asked.append((path, size))
        return not path.startswith("out/")

    context.deps = replace(context.deps, in_repository=in_repository)
    long = "/".join(["folder"] * 40)
    for name in ("docs/Übersicht.md", "out/table.csv", f"{long}/deep.md"):
        file = parts.working_copy / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"four")
    (parts.temp / "notes.md").write_bytes(b"four")
    save = tools.save_result
    await save(context, "docs/../docs/Übersicht.md", "overview.md")
    await save(context, "../working-copy/docs/Übersicht.md", "same.md", "working-copy")
    # Git leaves it out, or it lies beside the copy.
    await save(context, "out/table.csv")
    await save(context, "notes.md", place="temp")
    await save(context, "../temp/notes.md", "again.md")
    # The end of a very long path is cut off. It still counts as a copy.
    await save(context, f"{long}/deep.md")
    assert kept.copies.pop("deep.md") == f"{long[:199]}…"
    assert kept.copies == {
        "overview.md": "docs/Übersicht.md",
        "same.md": "docs/Übersicht.md",
        "table.csv": None,
        "notes.md": None,
        "again.md": None,
    }
    assert asked == [
        *([("docs/Übersicht.md", 4)] * 2),
        ("out/table.csv", 4),
        (f"{long}/deep.md", 4),
    ]
    # Nobody can say it without a working copy, and a text comes from no file.
    context.deps = replace(context.deps, in_repository=None)
    await save(context, "docs/Übersicht.md", "last.md")
    await tools.save_text(context, "same.md", "words")
    await _change(context, "same.md", "words")
    assert (kept.copies["last.md"], kept.copies["same.md"]) == (None, None)
    names = ["overview.md", "same.md", "table.csv", "notes.md", "again.md", "deep.md"]
    assert kept.from_workplace == [*names, "last.md"]


@pytest.mark.parametrize(
    ("call", "said"),
    [
        (lambda c: tools.save_text(c, "two words.md", "a"), "one word with an ending"),
        (lambda c: tools.save_text(c, "../a.md", "a"), "one word with an ending"),
        (lambda c: tools.save_text(c, "a.md", " "), "The text is empty."),
        (lambda c: tools.save_text(c, "a.md", "\ud800"), "not valid"),
        (lambda c: tools.save_text(c, "a.PDF", "a"), "cannot become a file of this"),
        (lambda c: _change(c, "a.docx", "b"), "cannot become a file of this kind"),
        (lambda c: _change(c, "a.md", "b"), "has no file a.md"),
        (lambda c: _change(c, "b.md", ""), "The passage is empty."),
        (lambda c: _change(c, "b.md", "c"), "does not stand in b.md"),
        (lambda c: _change(c, "b.md", "b", "a" * 101), "would be larger than"),
        (lambda c: _change(c, "b.md", "b", "\ud800"), "not valid"),
        (lambda c: _change(c, "b.md", "b", "a hidden"), "the credential for the"),
        (lambda c: tools.save_result(c, "gone.md"), "There is no file gone.md."),
        (lambda c: tools.save_result(c, "temp/a.md"), "a.md. Name the part with place"),
        (lambda c: tools.save_result(c, "../a.md"), "outside the working directory"),
        (lambda c: tools.save_result(c, "Makefile"), "one word with an ending"),
        (lambda c: tools.save_result(c, "."), "one word with an ending"),
        (lambda c: tools.save_result(c, ".git/config", "a.txt"), "belongs to Git"),
        (lambda c: tools.save_result(c, "large.bin"), "large.bin has more than"),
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
    around = replace(context.deps, holds=lambda content: b"hidden" in content)
    with pytest.raises(ToolFailed, match=said):
        await call(Context(around))
    assert kept.files == {"b.md": [b"b"]}


async def test_a_passage_of_a_file_is_replaced(context: Any, kept: Kept) -> None:
    kept.files["plan.md"] = [b"old", b"one\r\ntwo\r\nthree\r\n"]
    said = await _change(context, "plan.md", "one\ntwo\n", "1\n")
    assert said == "plan.md was saved to the files of the project as version 3."
    # The ends of the lines and the earlier versions stay.
    assert kept.files["plan.md"][1:] == [
        b"one\r\ntwo\r\nthree\r\n",
        b"1\r\nthree\r\n",
    ]
    await _change(context, "plan.md", "three", "")
    assert kept.files["plan.md"][-1] == b"1\r\n\r\n"


@pytest.mark.parametrize(
    ("content", "said"),
    [
        (b"aaa", "stands in x.txt more than once"),
        (b"\xff\xfe", "x.txt is no text in UTF-8"),
    ],
)
async def test_a_passage_has_to_stand_in_a_text_once(
    content: bytes, said: str, context: Any, kept: Kept
) -> None:
    kept.files["x.txt"] = [content]
    with pytest.raises(ToolFailed, match=said):
        await _change(context, "x.txt", "aa", "b")
    assert kept.files["x.txt"] == [content]


async def test_a_change_keeps_what_others_saved_meanwhile(
    context: Any, kept: Kept
) -> None:
    kept.files["plan.md"] = [b"one two"]
    kept.others = [b"one two three", b"zero one two three"]
    said = await _change(context, "plan.md", "two", "2")
    assert said.endswith("as version 4.")
    assert kept.files["plan.md"][-1] == b"zero one 2 three"
    # The passage can be gone in the newer version.
    kept.others = [b"nothing"]
    with pytest.raises(ToolFailed, match="does not stand in"):
        await _change(context, "plan.md", "one", "1")
    kept.others = [b"nothing"] * 3
    with pytest.raises(ToolFailed, match="Others change plan.md at this moment"):
        await _change(context, "plan.md", "nothing", "1")
    assert kept.files["plan.md"][-1] == b"nothing"


async def _read(context: Any, name: str, version: int | None = None) -> None:
    await tools.read_project_file(context, name, version=version)


async def _fetch(context: Any, name: str, version: int | None = None) -> None:
    await tools.fetch_project_file(context, name, version)


async def _save(context: Any, name: str, text: str) -> str:
    """Save a text from the workplace, as the other tool saves one directly."""
    context.deps.works_in.of("temp").joinpath("mine").write_text(text)
    return await tools.save_result(context, "mine", name, "temp")


async def _refused(saving: Awaitable[str]) -> str:
    with pytest.raises(ToolFailed) as refused:
        await saving
    return refused.value.message


def _newer(known: int, newest: int) -> str:
    return (
        f"plan.md is not saved, so that nothing gets lost. You know version {known} of"
        f" it. Meanwhile version {newest} came from a person. Read or fetch that one,"
        " make your changes in it and save it. If you cannot, save yours under another"
        " name and say so in your answer."
    )


def _not_seen(newest: int, origin: str = "a person") -> str:
    return (
        f"plan.md is not saved, so that nothing gets lost. The project has version"
        f" {newest} of it, from {origin}, and you have not seen that one. If yours is"
        " the next version of the same document, read or fetch that one and keep what"
        " it holds. If you cannot, or if yours is another document, save it under"
        " another name."
    )


@pytest.mark.parametrize("save", [_save, tools.save_text])
@pytest.mark.parametrize("look", [_read, _fetch])
async def test_a_file_is_not_saved_over_a_newer_one(
    look: Any, save: Any, context: Any, kept: Kept
) -> None:
    kept.files["plan.md"] = [b"zero", b"one"]
    await look(context, "plan.md")
    # Somebody saves it at the last moment. It stays refused until the agent has looked.
    kept.others = [b"by hand"]
    for _ in range(2):
        assert await _refused(save(context, "plan.md", "two")) == _newer(2, 3)
    assert kept.files["plan.md"] == [b"zero", b"one", b"by hand"]
    await look(context, "plan.md")
    assert (await save(context, "plan.md", "by hand, two")).endswith("as version 4.")
    # The agent knows what it saved itself.
    assert (await save(context, "plan.md", "three")).endswith("as version 5.")
    kept.others = [b"again"]
    assert await _refused(save(context, "plan.md", "four")) == _newer(5, 6)


@pytest.mark.parametrize("save", [_save, tools.save_text])
async def test_a_file_is_not_saved_over_one_that_the_agent_has_not_seen(
    save: Any, context: Any, kept: Kept
) -> None:
    kept.files["plan.md"] = [b"one", b"by hand"]
    assert await _refused(save(context, "plan.md", "new")) == _not_seen(2)
    kept.thread = "Offer"
    said = _not_seen(2, "the thread Offer")
    assert await _refused(save(context, "plan.md", "new")) == said
    # An older version does not count. To go back to it takes a look at the newest one.
    await _fetch(context, "plan.md", 1)
    assert await _refused(save(context, "plan.md", "one")) == said
    # Its number can be named too.
    await _read(context, "plan.md", 2)
    await _read(context, "plan.md", 1)
    assert (await save(context, "plan.md", "one")).endswith("as version 3.")
    assert (await save(context, "other.md", "new")).endswith("as version 1.")
    # Somebody takes a new name at the last moment.
    kept.others = [b"by hand"]
    said = _not_seen(1, "the thread Offer").replace("plan.md", "third.md")
    assert await _refused(save(context, "third.md", "new")) == said
    assert kept.files["third.md"] == [b"by hand"]


async def test_a_file_in_the_way_of_a_fetch_is_named(
    context: Any, kept: Kept, parts: Parts
) -> None:
    kept.files["plan.md"] = [b"by hand"]
    (parts.temp / "sub").mkdir()
    for path in ("plan.md", "sub/plan.md"):
        (parts.temp / path).write_text("new")
    hint = " A fetch replaces your file in temp, so rename it first."
    for path, place, ends in (
        ("plan.md", "temp", hint),
        ("../temp/sub/../plan.md", None, hint),
        ("sub/plan.md", "temp", ""),
    ):
        said = await _refused(tools.save_result(context, path, place=place))  # type: ignore[arg-type]
        assert said == _not_seen(1) + ends


async def test_what_an_agent_did_not_get_is_not_known(context: Any, kept: Kept) -> None:
    # Nobody opens the second one for this agent.
    kept.files = {"plan.md": [b"one"], "sign.png": [b"\x89PNG\0"]}
    with pytest.raises(ToolFailed):
        await tools.read_project_file(context, "plan.md", first_line=9)
    with pytest.raises(ToolFailed):
        await _read(context, "sign.png")
    assert context.deps.versions == {}


async def test_a_changed_passage_says_nothing_of_the_rest(
    context: Any, kept: Kept
) -> None:
    kept.files["plan.md"] = [b"one"]
    await _change(context, "plan.md", "one", "one two")
    assert await _refused(tools.save_text(context, "plan.md", "all")) == _not_seen(2)
    await _read(context, "plan.md")
    await _change(context, "plan.md", "two", "2")
    assert context.deps.versions == {"plan.md": 3}
    kept.others = [b"one 2, by hand"]
    await _change(context, "plan.md", "2", "3")
    assert kept.files["plan.md"][-1] == b"one 3, by hand"
    assert await _refused(tools.save_text(context, "plan.md", "all")) == _newer(3, 5)


async def test_a_copy_follows_one_of_the_same_file(
    context: Any, kept: Kept, parts: Parts
) -> None:
    (parts.working_copy / "docs").mkdir()
    for path in ("README.md", "docs/README.md"):
        (parts.working_copy / path).write_text(path)
    context.deps = replace(context.deps, in_repository=lambda path, size: True)

    async def save(path: str) -> str:
        return await tools.save_result(context, path, "plan.md")

    assert (await save("README.md")).endswith("as version 1.")
    # Another agent does not know that version. The repository decides on the same file.
    context.deps.versions.clear()
    assert await _refused(save("docs/README.md")) == _not_seen(1)
    (parts.working_copy / "README.md").write_text("changed")
    kept.others = [b"by another agent"]
    assert (await save("README.md")).endswith("as version 3.")
    assert kept.copies["plan.md"] == "README.md"
    # What a person saved is no copy.
    context.deps.versions.clear()
    kept.copies["plan.md"] = None
    (parts.working_copy / "README.md").write_text("changed once more")
    assert await _refused(save("README.md")) == _not_seen(3)
    await _read(context, "plan.md")
    assert (await save("README.md")).endswith("as version 4.")


@pytest.mark.parametrize("belongs_to", FileSide)
async def test_an_agent_hears_what_no_agent_changes(
    belongs_to: FileSide, context: Any, kept: Kept
) -> None:
    kept.files["plan.md"] = [b"one"]
    # A text cannot follow a copy, and nothing follows an attachment.
    kept.side = belongs_to
    kept.copies["plan.md"] = "plan.md" if belongs_to == FileSide.RESULTS else None
    kept.refuses = "The server says why."
    said = await _refused(tools.save_text(context, "plan.md", "new"))
    if belongs_to == FileSide.ATTACHMENTS:
        # The agent has not seen it, so the server is not asked.
        assert said == (
            "plan.md is not saved, so that nothing gets lost. It is an attachment of"
            " the project, and only the coordinator changes one. Save yours under"
            " another name."
        )
        await _read(context, "plan.md")
        said = await _refused(tools.save_text(context, "plan.md", "new"))
    assert said == "The server says why."


async def test_an_attachment_is_saved_like_a_text(context: Any, kept: Kept) -> None:
    kept.side = FileSide.ATTACHMENTS
    save = tools.save_attachment
    said = "hours.md was saved to the files of the project as version 1."
    assert await save(context, "hours.md", "open") == said
    kept.files["plan.md"] = [b"one", b"by hand"]
    # What a person put there is not lost.
    assert await _refused(save(context, "plan.md", "new")) == _not_seen(2)
    await _read(context, "plan.md")
    assert (await save(context, "plan.md", "by hand, new")).endswith("version 3.")
    assert (await save(context, "plan.md", "by hand, new")).startswith(
        "plan.md holds the same as version 3"
    )
    assert "no text" not in await _refused(save(context, "../plan.md", "new"))
    assert "cannot become a file" in await _refused(save(context, "plan.pdf", "new"))
    assert kept.attachments == ["hours.md", "plan.md"]


async def test_the_server_says_that_a_result_has_the_name(
    context: Any, kept: Kept
) -> None:
    # The agent has not seen it, and the content is the same. Neither counts here.
    kept.files["plan.md"] = [b"one"]
    kept.refuses = "The server says why."
    for text in ("one", "two"):
        saving = tools.save_attachment(context, "plan.md", text)
        assert await _refused(saving) == "The server says why."


async def test_only_a_person_puts_an_attachment_on_a_disk(tmp_path: Path) -> None:
    listed = FilesAtServer(Server(), uuid4(), 1, ())
    files = FilesAtDisk(Disk(tmp_path), "parking", uuid4(), listed)
    around: Any = Mock(deps=Surroundings(None, Mock(), files=files))
    said = await _refused(tools.save_attachment(around, "hours.md", "open"))
    assert said == (
        "The files of this project lie on a disk. Only a person puts an attachment"
        " there, by hand. Suggest it in your answer."
    )
    assert not list((tmp_path / "parking").iterdir())


async def test_a_file_that_is_not_reported_yet_is_not_lost(tmp_path: Path) -> None:
    # Another agent saved it on the disk a moment ago. The server does not know it yet
    # when this agent looks, and would take the next version when it does.
    server = Mock(wraps=Server())
    server.list_files = AsyncMock(return_value=FilesListed(files=()))
    listed = FilesAtServer(server, uuid4(), 1, ())
    files = FilesAtDisk(Disk(tmp_path), "parking", uuid4(), listed)
    await files.save(NewVersion("offer.md", b"one"))
    around: Any = Mock(deps=Surroundings(None, Mock(), files=files))
    said = await _refused(tools.save_text(around, "offer.md", "two"))
    assert "It is an attachment of the project" in said
    assert (await files.read("offer.md", None)).content == b"one"


async def test_a_file_can_go_while_an_agent_works(context: Any, kept: Kept) -> None:
    kept.files["plan.md"] = [b"one", b"two"]
    await _read(context, "plan.md")
    # It goes at the last moment.
    kept.goes = True
    assert (await _save(context, "plan.md", "three")).endswith("as version 1.")
    assert context.deps.versions == {"plan.md": 1}


async def test_the_same_content_makes_no_new_version(context: Any, kept: Kept) -> None:
    kept.files["plan.md"] = [b"one"]
    await _read(context, "plan.md")
    # The worker was lost before it could store what the first call gave back.
    kept.files["plan.md"].append(b"two")
    said = (
        "plan.md holds the same as version 2 in the files of the project. So there is"
        " no new version."
    )
    assert await _save(context, "plan.md", "two") == said
    assert (await _save(context, "plan.md", "owt")).endswith("as version 3.")
    context.deps.versions.clear()
    assert await tools.save_text(context, "plan.md", "owt") == said.replace("2", "3")
    assert kept.files["plan.md"] == [b"one", b"two", b"owt"]


async def test_a_save_ends_when_others_do_not(
    context: Any, kept: Kept, parts: Parts
) -> None:
    (parts.working_copy / "plan.md").write_text("mine")
    context.deps = replace(context.deps, in_repository=lambda path, size: True)
    kept.files["plan.md"], kept.copies["plan.md"] = [b"0"], "plan.md"
    kept.others = [b"1", b"2", b"3", b"4"]
    said = await _refused(tools.save_result(context, "plan.md"))
    assert said == "Others change plan.md at this moment. Read it and try it again."
    assert kept.others == [b"4"]


async def test_the_stored_steps_hold_what_an_agent_knows(kept: Kept) -> None:
    kept.files = {"plan.md": [b"one"], "fees.md": [b"1", b"the token"]}
    first = [("read_project_file", {"name": one}) for one in kept.files]
    change = {"name": "plan.md", "passage": "one", "new": "two"}
    plays = [first, [("list_project_files", {})], [("change_project_file", change)]]
    seen: list[ModelMessage] = []

    def answer(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        seen[:] = messages
        done = sum(isinstance(one, ModelResponse) for one in messages)
        if done == len(plays):
            return ModelResponse([TextPart("done")])
        return ModelResponse([ToolCallPart(*call) for call in plays[done]])

    toolset = FunctionToolset(
        [tools.read_project_file, tools.list_project_files, tools.change_project_file]
    )
    agent = Agent(
        FunctionModel(answer),
        deps_type=Surroundings,
        toolsets=[Noted(Struck(toolset))],
    )
    no_tree: Any = None
    around = Surroundings(
        None, no_tree, files=kept, strike=lambda text: text.replace("token", "***")
    )
    await agent.run("Go.", deps=around)
    steps: list[Step] = []

    async def store(
        step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        steps.append(step)
        return given(StepStored, messages=())

    conversation = Conversation([], store)
    for message in seen:
        await conversation.add(message)
    stored = Conversation(steps, store).messages
    assert versions_in(stored) == {"plan.md": 2, "fees.md": 2} == around.versions
    assert versions_in(stored[:3]) == {"plan.md": 1, "fees.md": 2}
    assert versions_in(stored[3:5]) == {}
    # The model gets the text alone, without the credential.
    told = [
        part.content
        for message in stored
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    assert told[:2] == ["1\tone", "1\tthe ***"]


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
        self.copy_of: str | None = None
        self.side = FileSide.RESULTS
        self.saved_at = WHEN
        self.left_out = 2

    async def save_part(
        self, request: SavePart
    ) -> PartKept | FileSaved | Outdated | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        if request.made_from not in (None, self.version):
            return Outdated()
        self.parts.append(request.content)
        self.copy_of = request.copy_of
        if request.as_attachment:
            self.side = FileSide.ATTACHMENTS
        whole = sum(map(len, self.parts)) == request.size
        return FileSaved(version=self.version) if whole else PartKept()

    async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        self.copy_of = request.copy_of
        return FileSaved(version=request.version)

    async def list_files(self, request: ListFiles) -> FilesListed | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        if request.name is not None:
            is_there = request.name == "a.bin"
            return FilesListed(files=(self._file(),) if is_there else ())
        return FilesListed(files=(self._file(),), results_left_out=self.left_out)

    async def read_part(self, request: ReadPart) -> PartRead | NotAllowed:
        if self._refuses is not None:
            return NotAllowed(reason=self._refuses)
        self.asked.append((request.version, request.number))
        return PartRead(file=self._file(), content=self.parts[request.number - 1])

    def _file(self) -> ProjectFile:
        size = sum(map(len, self.parts))
        return ProjectFile(
            name="a.bin",
            version=self.version,
            size=size,
            belongs_to=self.side,
            saved_at=self.saved_at,
            thread="Count",
            by_coordinator=True,
            copy_of=self.copy_of,
        )


async def test_a_file_travels_to_the_server_and_back_in_parts() -> None:
    server = Server()
    files = FilesAtServer(server, uuid4(), 1, ())
    assert await files.save(NewVersion("a.bin", LARGE)) == 1
    assert len(server.parts) == 3
    assert (await files.read("a.bin", None)).content == LARGE
    # What follows belongs to the version that the first part had.
    assert server.asked == [(None, 1), (1, 2), (1, 3)]
    # The next piece of the same file does not fetch it again as a whole.
    assert (await files.read("a.bin", None)).content == LARGE
    assert server.asked[3:] == [(None, 1)]
    server.version = 2
    assert (await files.read("a.bin", None)).version == 2
    assert await files.listed() == Listed(
        (FileInList("a.bin", 2, len(LARGE), WHEN, "Count", by_coordinator=True),),
        results_left_out=2,
    )


async def test_a_file_that_was_given_anew_is_fetched_again() -> None:
    server = Server()
    files = FilesAtServer(server, uuid4(), 1, ())
    await files.save(NewVersion("a.bin", b"old text"))
    assert (await files.read("a.bin", None)).content == b"old text"
    # A person removed the file and gave one of the same name. It begins at 1 again.
    server.parts = [b"new text"]
    server.saved_at = WHEN + timedelta(minutes=1)
    assert (await files.read("a.bin", None)).content == b"new text"


async def test_the_server_hears_that_a_file_is_an_attachment() -> None:
    files = FilesAtServer(Server(), uuid4(), 1, ())
    await files.save(NewVersion("a.bin", LARGE, as_attachment=True))
    (told,) = (await files.listed()).files
    assert told.side == FileSide.ATTACHMENTS


async def test_a_newer_version_is_told_at_both_places(tmp_path: Path) -> None:
    server = Server()
    at_server = FilesAtServer(server, uuid4(), 1, ())
    at_disk = FilesAtDisk(Disk(tmp_path), "parking", uuid4(), at_server)
    await at_server.save(NewVersion("a.md", b"a", made_from=1))
    server.version = 2
    with pytest.raises(OutdatedError):
        await at_server.save(NewVersion("a.md", b"a", made_from=1))
    # On a disk a person can put a file there, which nobody reports.
    assert await at_disk.save(NewVersion("a.md", b"one", made_from=0)) == 1
    with pytest.raises(OutdatedError):
        await at_disk.save(NewVersion("a.md", b"other", made_from=0))
    assert await at_disk.save(NewVersion("a.md", b"two", made_from=1)) == 2
    for made_from in (1, 3):
        with pytest.raises(OutdatedError):
            await at_disk.save(NewVersion("a.md", b"three", made_from))
    (tmp_path / "parking" / "a (3).md").write_text("three")
    with pytest.raises(OutdatedError):
        await at_disk.save(NewVersion("a.md", b"four", made_from=2))
    assert (await at_disk.read("a.md", None)).content == b"three"
    names = {one.name for one in (tmp_path / "parking").iterdir()}
    assert names == {"a.md", "a (2).md", "a (3).md"}


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_an_agent_is_told_what_is_a_copy(place: str, tmp_path: Path) -> None:
    server = Server()
    files: ProjectFiles = FilesAtServer(server, uuid4(), 1, ())
    if place == "disk":
        listed = FilesAtServer(server, uuid4(), 1, ())
        files = FilesAtDisk(Disk(tmp_path), "parking", uuid4(), listed)
    around: Any = Mock(deps=Surroundings(None, Mock(), files=files))
    await files.save(NewVersion("a.bin", b"", copy_of="docs/a.bin"))
    _, first, *_ = (await tools.list_project_files(around)).splitlines()
    assert first.endswith("by the coordinator, a copy of docs/a.bin in the repository)")
    # The next version can be no copy.
    await files.save(NewVersion("a.bin", b""))
    server.version = 2
    _, first, *_ = (await tools.list_project_files(around)).splitlines()
    assert first.endswith("by the coordinator)")


async def test_an_agent_hears_what_the_server_refuses(tmp_path: Path) -> None:
    server = Server("That is too much.")
    at_server = FilesAtServer(server, uuid4(), 1, ())
    at_disk = FilesAtDisk(Disk(tmp_path), "parking", uuid4(), at_server)
    for files in (at_server, at_disk):
        with pytest.raises(ToolFailed, match="too much"):
            await files.save(NewVersion("a.bin", b"a"))
        with pytest.raises(ToolFailed, match="too much"):
            await files.listed()
        with pytest.raises(ToolFailed, match="too much"):
            await at_server.newest("a.bin")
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
        files = FilesAtServer(server, uuid4(), 1, ())
        await files.save(NewVersion("a.bin", b"a"))


async def test_the_disk_says_what_it_has_and_the_server_from_whom(
    tmp_path: Path,
) -> None:
    project_id = uuid4()
    server = Server()
    # The list of the server is whole, so what it does not name is from a person.
    server.left_out = 0
    files = FilesAtDisk(
        Disk(tmp_path), "parking", project_id, FilesAtServer(server, uuid4(), 1, ())
    )
    assert await files.save(NewVersion("a.bin", b"a")) == 1
    (tmp_path / "parking" / "paper.txt").write_text("words")
    listed = await files.listed()
    assert [(one.name, one.thread, one.side) for one in listed.files] == [
        ("a.bin", "Count", "results"),
        ("paper.txt", None, "attachments"),
    ]
    assert listed.results_left_out == 0
    for one in listed.files:
        assert await files.newest(one.name) == one
    assert await files.newest("gone.txt") is None
    assert (await files.read("paper.txt", None)).content == b"words"
