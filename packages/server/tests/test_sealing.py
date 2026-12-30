"""A sealed text opens with its key and for its purpose alone."""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest

from benethos_officina_server.data.sealing import (
    KeyFileError,
    Seal,
    SealError,
    read_seal,
)


def test_a_text_opens_with_its_key_and_its_purpose() -> None:
    key, text = secrets.token_bytes(32), secrets.token_urlsafe()
    seal = Seal(key)
    sealed = seal.close(text, "one")
    assert text.encode() not in sealed
    assert Seal(key).open(sealed, "one") == text
    # The same text looks different each time.
    assert seal.close(text, "one") != sealed
    for other, purpose, content in (
        (seal, "two", sealed),
        (Seal(secrets.token_bytes(32)), "one", sealed),
        (seal, "one", sealed[:-1]),
        (seal, "one", b""),
    ):
        with pytest.raises(SealError):
            other.open(content, purpose)


def test_the_key_is_read_from_a_file(tmp_path: Path) -> None:
    file, key = tmp_path / "key", secrets.token_bytes(32)
    file.write_text(f"{key.hex()}\n", encoding="ascii")
    assert Seal(key).open(read_seal(file).close("a", "b"), "b") == "a"


@pytest.mark.parametrize("change", [lambda key: key[:-2], lambda key: "ü" + key[1:]])
def test_a_key_file_that_is_wrong_is_named_without_its_content(
    change: object, tmp_path: Path
) -> None:
    file, key = tmp_path / "key", secrets.token_hex(32)
    assert callable(change)
    file.write_text(change(key), encoding="utf-8")
    with pytest.raises(KeyFileError) as failure:
        read_seal(file)
    assert str(file) in str(failure.value)
    assert key[1:-2] not in str(failure.value)


def test_a_key_file_that_is_missing_is_named(tmp_path: Path) -> None:
    with pytest.raises(KeyFileError, match="cannot be read: FileNotFoundError"):
        read_seal(tmp_path / "key")
