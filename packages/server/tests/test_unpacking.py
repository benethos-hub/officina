"""The files of a packed repository are read out of its parts."""

from __future__ import annotations

import random
import struct
import zlib
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest

from benethos_officina_common.messaging.files import FILE_PART, parts_of
from benethos_officina_server.domain.projects.unpacking import (
    UnsafePackError,
    unpacking,
)


def _zipped(tree: dict[str, bytes], kind: int = ZIP_DEFLATED) -> bytes:
    target = BytesIO()
    with ZipFile(target, "w", kind) as made:
        for path, content in tree.items():
            made.writestr(ZipInfo(path), content, kind)
    return target.getvalue()


class Stored:
    """A pack in its parts. It notes which of them are loaded."""

    def __init__(self, content: bytes) -> None:
        self.content = content
        self.loaded: list[int] = []

    async def load(self, number: int) -> bytes:
        assert 1 <= number <= parts_of(len(self.content))
        self.loaded.append(number)
        return self.content[(number - 1) * FILE_PART :][:FILE_PART]

    async def files(self) -> dict[str, bytes]:
        """Return what each file holds. The parts of the list are not noted."""
        pack = await unpacking(len(self.content), self.load)
        self.loaded.clear()
        return {
            file.filename: b"".join([piece async for piece in pack.content(file)])
            for file in pack.files
        }


@pytest.mark.parametrize("kind", [ZIP_STORED, ZIP_DEFLATED])
async def test_each_part_is_loaded_once_and_in_its_order(kind: int) -> None:
    # Bytes that do not get smaller. Files begin and end anywhere in a part.
    chance = random.Random(1)
    sizes = [0, 10, 1_300_000, 0, 499_900, *[7_001] * 200, 2 * FILE_PART]
    tree = {f"{n}.bin": chance.randbytes(size) for n, size in enumerate(sizes)}
    stored = Stored(_zipped(tree, kind))
    assert await stored.files() == tree
    # The last part can hold the end of the list alone.
    assert stored.loaded == list(range(1, len(stored.loaded) + 1))
    assert len(stored.loaded) >= parts_of(len(stored.content)) - 1


async def test_what_gets_much_larger_comes_in_pieces() -> None:
    stored = Stored(_zipped({"zeros": bytes(20_000_000)}))
    pack = await unpacking(len(stored.content), stored.load)
    pieces = [len(piece) async for piece in pack.content(pack.files[0])]
    assert sum(pieces) == 20_000_000
    assert max(pieces) <= 256_000


@pytest.mark.parametrize("count", [0, 12_000])
async def test_a_pack_can_hold_no_file_or_very_many(count: int) -> None:
    # The list of so many files does not fit into one part.
    tree = {f"src/{n:05}/main.py": str(n).encode() for n in range(count)}
    assert await Stored(_zipped(tree)).files() == tree


@pytest.mark.parametrize(
    "names",
    [
        ("../outside",),
        ("src/../../outside",),
        ("src/.. /outside",),
        ("./main.py",),
        ("/etc/outside",),
        ("src//main.py",),
        ("src/",),
        ("C:outside",),
        ("src/line\nbreak",),
        (".git/config",),
        ("src/.GIT. /hooks/x",),
        ("git~1/x",),
        ("src/:stream/y",),
        ("bin", "bin/count"),
        ("bin/for/all/count", "bin"),
    ],
)
async def test_a_name_that_is_not_safe_is_refused(names: tuple[str, ...]) -> None:
    tree = dict.fromkeys(("a.txt", *names), b"")
    with pytest.raises(UnsafePackError):
        await Stored(_zipped(tree)).files()


@pytest.mark.parametrize("other", [b"a.txt", b"b\\txt", b"b\x00txt"])
async def test_a_name_that_no_worker_writes_is_refused(other: bytes) -> None:
    content = _zipped({"a.txt": b"1", "b.txt": b"2"}).replace(b"b.txt", other)
    with pytest.raises(UnsafePackError):
        await Stored(content).files()


@pytest.mark.parametrize("other", ["b.txt", "../../outside", ".git/config"])
async def test_an_entry_with_a_second_name_is_refused(other: str) -> None:
    info = ZipInfo("a.txt")
    # The field for a name in Unicode: its version, the sum of the first name, the name.
    field = struct.pack("<BL", 1, zlib.crc32(b"a.txt")) + other.encode()
    info.extra = struct.pack("<HH", 0x7075, len(field)) + field
    target = BytesIO()
    with ZipFile(target, "w") as made:
        made.writestr(info, b"1")
    with pytest.raises(UnsafePackError):
        await Stored(target.getvalue()).files()


async def test_a_name_with_dots_and_other_letters_is_fine() -> None:
    tree = dict.fromkeys(
        ("..a/b..c", ".github/x.yml", "git~10/x", "f\u00fcr/a b", "ab:c"), b""
    )
    assert await Stored(_zipped(tree)).files() == tree


async def test_what_is_no_archive_is_refused() -> None:
    whole = _zipped({"a.txt": b"1"})
    for content in (b"", b"no archive", whole[:-10], b"a" * FILE_PART * 2):
        with pytest.raises(UnsafePackError):
            await Stored(content).files()
