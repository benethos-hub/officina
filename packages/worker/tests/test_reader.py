"""A file that nobody knows is opened in a container that reaches nothing."""

from __future__ import annotations

import asyncio
import subprocess
import threading
import time
from io import BytesIO
from typing import Any, get_args
from uuid import uuid4

import docx
import openpyxl
import pytest
from PIL import Image
from pypdf import PdfWriter

from benethos_officina_worker.reading.program.answers import (
    Answer,
    Document,
    Picture,
    Reason,
    Refused,
)
from benethos_officina_worker.reading.program.main import prepared
from benethos_officina_worker.reading.reader import MOST_PICTURES, SENTENCES, Reader
from benethos_officina_worker.shared import containers, runtime
from benethos_officina_worker.shared.containers import ContainerError, Containers


class Answering(Containers):
    """Containers in which no program runs. They answer what a test says."""

    def __init__(self, code: int = 0, written: bytes = b"") -> None:
        super().__init__("no-image")
        self._answer = (code, written)
        self._lock = threading.Lock()
        self.count = self.running = self.most = 0

    def ask_about(self, content: bytes, *arguments: str) -> tuple[int, bytes]:
        with self._lock:
            self.count += 1
            self.running += 1
            self.most = max(self.most, self.running)
        time.sleep(0.02)
        with self._lock:
            self.running -= 1
        return self._answer


@pytest.mark.parametrize(
    ("line", "answer"),
    [
        (
            '{"outcome": "picture", "kind": "image/png", "original": [9, 8],'
            ' "shown": [3, 2], "turned": true}',
            Picture("image/png", (9, 8), (3, 2), turned=True),
        ),
        (
            '{"outcome": "document", "kind": "word", "parts": null, "cut": true}',
            Document("word", None, cut=True),
        ),
        ('{"outcome": "refused", "reason": "scan"}', Refused("scan")),
    ],
)
async def test_an_answer_and_what_follows_it_come_back(
    line: str, answer: Answer
) -> None:
    reader = Reader(Answering(0, line.encode() + b"\none\ntwo"))
    assert await reader.prepared(b"") == (answer, b"one\ntwo")


@pytest.mark.parametrize(
    ("code", "reason"),
    [(124, "too_large"), (137, "too_large"), (139, "broken"), (134, "broken")],
)
async def test_a_program_that_a_file_brings_to_an_end_is_no_fault_of_the_worker(
    code: int, reason: Any
) -> None:
    assert await Reader(Answering(code)).prepared(b"") == (Refused(reason), b"")


@pytest.mark.parametrize(
    ("code", "written"), [(1, b""), (125, b""), (127, b""), (0, b"{}\n"), (0, b"")]
)
async def test_a_worker_whose_program_does_not_run_says_so(
    code: int, written: bytes
) -> None:
    with pytest.raises(ContainerError, match="gave no answer"):
        await Reader(Answering(code, written)).prepared(b"")


DOCUMENT = b'{"outcome": "document", "kind": "pdf", "parts": 1, "cut": false}\n'


async def test_a_file_is_opened_once_and_not_beside_another_one() -> None:
    fake = Answering(0, DOCUMENT)
    reader = Reader(fake)
    names = [b"one", b"two", b"one", b"three", b"one"]
    await asyncio.gather(*map(reader.prepared, names))
    assert (fake.count, fake.most) == (3, 1)


async def test_as_many_files_are_kept_as_an_agent_gets_pictures() -> None:
    fake = Answering(0, DOCUMENT)
    reader = Reader(fake)
    for number in (*range(MOST_PICTURES), 0):
        await reader.prepared(b"%d" % number)
    assert fake.count == MOST_PICTURES
    for number in (MOST_PICTURES, 0):
        await reader.prepared(b"%d" % number)
    assert fake.count == MOST_PICTURES + 2


async def test_a_file_that_is_kept_does_not_wait_for_another_one() -> None:
    held = threading.Event()

    class Holding(Answering):
        def ask_about(self, content: bytes, *arguments: str) -> tuple[int, bytes]:
            # The second file is open until the test lets it go. A thread that ends
            # early would not give up the loop, and a busy machine could not be told
            # from a file that waits.
            if content.endswith(b"two"):
                held.wait(30)
            return super().ask_about(content, *arguments)

    reader = Reader(Holding(0, DOCUMENT))
    await reader.prepared(b"one")
    other = asyncio.create_task(reader.prepared(b"two"))
    await asyncio.sleep(0)
    await reader.prepared(b"one")
    assert not other.done()
    held.set()
    await other


async def test_a_file_that_was_refused_is_opened_again() -> None:
    fake = Answering(0, b'{"outcome": "refused", "reason": "library"}\n')
    reader = Reader(fake)
    for _ in range(2):
        assert await reader.prepared(b"one") == (Refused("library"), b"")
    assert fake.count == 2


def _made(document: Any, *arguments: Any, **more: Any) -> bytes:
    written = BytesIO()
    document.save(written, *arguments, **more)
    return written.getvalue()


def _empty_pdf() -> bytes:
    made, written = PdfWriter(), BytesIO()
    made.add_blank_page(100, 100)
    made.encrypt("a word", algorithm="AES-256")
    made.write(written)
    return written.getvalue()


def _scan() -> bytes:
    pages = [Image.effect_noise((200, 300), one) for one in (5, 50)]
    return _made(pages[0], "PDF", save_all=True, append_images=pages[1:])


async def test_the_image_reads_every_kind_of_file(sandbox_image: str) -> None:
    document = docx.Document()
    document.add_paragraph("Müller, 3 €")
    book = openpyxl.Workbook()
    assert book.active is not None
    book.active["C2"] = 5
    photo = Image.effect_noise((3_000, 20), 50).convert("RGB")
    files = {
        "word": _made(document),
        "excel": _made(book),
        "pdf": _empty_pdf(),
        "photo": _made(photo, "JPEG"),
        "drawing": _made(photo, "PNG"),
        "moving": _made(photo, "GIF"),
        "web": _made(photo, "WEBP"),
        "text": b"A text",
    }
    reader = Reader(Containers(sandbox_image))
    answers = dict(
        zip(
            files,
            await asyncio.gather(*map(reader.prepared, files.values())),
            strict=True,
        )
    )
    assert answers["pdf"] == (Refused("password"), b"")
    assert answers["word"][1].decode() == "Müller, 3 €"
    for name, content in files.items():
        # The image and the tests have the same libraries.
        assert answers[name][0] == prepared(content)[0], name
    assert await reader.prepared(files["photo"]) == answers["photo"]
    scan = _scan()
    page, data = await reader.prepared(scan, 2)
    assert (page, data) == prepared(scan, 2)
    assert isinstance(page, Picture) and page.pages == 2


SEES = """
import os, socket, sys

content = sys.stdin.buffer.read()
print(len(content), os.getuid() != 0, os.path.exists("/workplace"))
print(sorted(name for name in os.environ if "proxy" not in name.lower()))
try:
    open("/a", "w")
except OSError as error:
    print(error.strerror)
try:
    socket.create_connection(("192.0.2.1", 80), 2)
except OSError as error:
    print(error.strerror)
"""


def test_the_program_sees_the_file_and_nothing_else(
    sandbox_image: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OFFICINA_WORKER_SOMETHING", "a secret")
    place = Containers(sandbox_image)
    code, written = place.ask_about(b"12345", "python3", "-I", "-c", SEES)
    assert code == 0
    first, names, *refused = written.decode().splitlines()
    assert first == "5 True False"
    assert "OFFICINA" not in names
    assert refused == ["Read-only file system", "Network is unreachable"]


@pytest.mark.parametrize(
    ("program", "within", "code"),
    [
        ("import time; time.sleep(60)", 2, 124),
        ("while True: pass", 2, 124),
        # Python alone can need seconds for its start on a busy machine.
        ("x = b'x' * 2_000_000_000", 60, 137),
        ("import os; os.abort()", 60, 134),
        ("import sys; sys.exit(3)", 60, 3),
    ],
)
def test_a_program_ends_at_its_limits(
    program: str,
    within: int,
    code: int,
    sandbox_image: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(containers, "_ASK_ABOUT_WITHIN", within)
    # The container can start slowly too, and that is not what ends the program here.
    monkeypatch.setattr(runtime, "LEEWAY", 120)
    place = Containers(sandbox_image)
    ended = place.ask_about(b"", "python3", "-I", "-c", program)
    assert ended == (code, b"")


def test_a_program_that_writes_without_an_end_is_removed(
    sandbox_image: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = uuid4()
    monkeypatch.setattr(containers, "uuid4", lambda: name)
    program = "import os\nwhile True: os.write(1, bytes(100_000))"
    with pytest.raises(ContainerError, match="did not come to an end"):
        Containers(sandbox_image).ask_about(b"", "python3", "-c", program)
    words = ("docker", "ps", "--all", "--quiet", "--filter", f"name={name.hex}")
    assert subprocess.run(words, check=True, capture_output=True).stdout == b""


def test_every_reason_has_its_sentence() -> None:
    assert set(SENTENCES) == set(get_args(Reason.__value__))
