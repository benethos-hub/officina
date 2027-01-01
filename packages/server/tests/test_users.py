"""Users are made on the machine of the server, and no password is stored."""

from __future__ import annotations

import asyncio
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

import benethos_officina_server
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.users import passwords as module
from benethos_officina_server.domain.users.brakes import BusyError
from benethos_officina_server.domain.users.names import NameRefusedError
from benethos_officina_server.domain.users.passwords import (
    Passwords,
    one_time_password,
)
from benethos_officina_server.domain.users.users import (
    OneTimePassword,
    UserRefusedError,
    Users,
)


@pytest.fixture(autouse=True)
def cheap_hashes() -> None:
    """These tests hash with the numbers of a running server."""


@pytest.fixture
def passwords() -> Passwords:
    return Passwords()


@pytest.fixture
def users(database: Database, passwords: Passwords) -> Users:
    return Users(database, passwords)


def _stored(tables: str) -> list[tuple[str, str, str, bool, datetime | None]]:
    with psycopg.connect(tables) as connection:
        return connection.execute(
            "SELECT name, password_hash, role, active, one_time_ends_at FROM users"
        ).fetchall()


async def test_an_administrator_gets_a_password_that_is_stored_as_a_hash(
    users: Users, passwords: Passwords, tables: str
) -> None:
    made = await users.create_administrator("  Ada ")
    ((name, stored, role, active, until),) = _stored(tables)
    assert (name, role, active) == ("Ada", "administrator", True)
    assert until == made.holds_until
    week = made.holds_until - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < week <= timedelta(days=7)
    assert stored.startswith("$argon2id$v=19$m=65536,t=2,p=1$")
    assert made.password not in stored
    assert made.password not in repr(made)
    assert await passwords.matches(made.password, stored)
    assert not await passwords.matches(made.password + "x", stored)


@pytest.mark.parametrize(
    "second", ["ada löw", "ADA LÖW", " Ada Lo\u0308w ", "Ａda Löw"]
)
async def test_a_name_belongs_to_one_user(users: Users, second: str) -> None:
    await users.create_administrator("Ada L\u00f6w")
    with pytest.raises(UserRefusedError, match="already"):
        await users.create_administrator(second)


async def test_two_that_come_at_once_do_not_both_get_a_name(
    users: Users, tables: str
) -> None:
    both = await asyncio.gather(
        users.create_administrator("Ada"),
        users.create_administrator("ada"),
        return_exceptions=True,
    )
    assert {type(one) for one in both} == {OneTimePassword, UserRefusedError}
    assert len(_stored(tables)) == 1


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        (" ", "needs a name"),
        ("a" * 61, "at most 60"),
        ("a\nb", "not shown"),
        ("a\u200bb", "not shown"),
        ("a\ud800", "not shown"),
    ],
)
async def test_a_name_that_is_none_is_refused(
    users: Users, tables: str, name: str, reason: str
) -> None:
    with pytest.raises(NameRefusedError, match=reason):
        await users.create_administrator(name)
    assert _stored(tables) == []


async def test_a_new_password_takes_the_place_of_the_old_one(
    users: Users, passwords: Passwords, tables: str
) -> None:
    first = await users.create_administrator("Ada")
    await users.create_administrator("Bob")
    second = await users.give_one_time_password("ADA")
    assert second.name == "Ada"
    stored = {name: password for name, password, *_ in _stored(tables)}
    assert await passwords.matches(second.password, stored["Ada"])
    assert not await passwords.matches(first.password, stored["Ada"])
    assert not await passwords.matches(second.password, stored["Bob"])


async def test_nobody_gets_a_password_who_is_missing_or_switched_off(
    users: Users, tables: str
) -> None:
    with pytest.raises(UserRefusedError, match="no user"):
        await users.give_one_time_password("Ada")
    await users.create_administrator("Ada")
    before = _stored(tables)
    with psycopg.connect(tables) as connection:
        connection.execute("UPDATE users SET active = false")
    with pytest.raises(UserRefusedError, match="switched off"):
        await users.give_one_time_password("Ada")
    assert _stored(tables)[0][1] == before[0][1]


def test_one_time_passwords_differ_and_are_long_enough() -> None:
    made = {one_time_password() for _ in range(100)}
    assert len(made) == 100
    assert {len(one) for one in made} == {23}


@pytest.mark.parametrize("number", ["_MEMORY", "_PASSES"])
def test_no_setting_changes_the_work_of_a_hash(number: str) -> None:
    """Each number is set once, to a constant. Nothing else names it but its use."""
    source = Path(benethos_officina_server.__file__).parent
    texts = [file.read_text(encoding="utf-8") for file in source.rglob("*.py")]
    lines = [line for text in texts for line in text.splitlines() if number in line]
    is_set, is_used = lines
    assert re.fullmatch(rf"{number} = [0-9 *]+(#.*)?", is_set)
    assert is_used.endswith(f"={number},")


async def test_a_password_can_hold_any_character(passwords: Passwords) -> None:
    for text in ("ü" * 15, "🔑" * 256, "half \ud800 of a character"):
        stored = await passwords.hash(text)
        assert await passwords.matches(text, stored)
        assert not await passwords.matches(text[:-1], stored)
    # Two ways to write the same letter.
    assert await passwords.matches("u\u0308" * 15, await passwords.hash("\u00fc" * 15))


async def test_a_user_that_is_missing_takes_the_same_work(
    passwords: Passwords, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The time is not measured, since that depends on the machine."""
    hashed: list[str] = []
    before = module._hash

    def count(password: str) -> str:
        hashed.append(password)
        return before(password)

    monkeypatch.setattr(module, "_hash", count)
    assert not await passwords.matches("a password", None)
    assert hashed == ["a password"]


async def test_so_many_wait_and_the_next_one_is_refused(
    passwords: Passwords, monkeypatch: pytest.MonkeyPatch
) -> None:
    go_on = threading.Event()

    def held(password: str) -> str:
        go_on.wait(10)
        return password

    monkeypatch.setattr(module, "_hash", held)
    waiting = [asyncio.create_task(passwords.hash(str(one))) for one in range(60)]
    await asyncio.sleep(0)
    with pytest.raises(BusyError, match="5 seconds") as refused:
        await passwords.hash("one more")
    assert "wrong" not in str(refused.value)
    # One that nobody waits for any more frees its place.
    waiting[-1].cancel()
    await asyncio.sleep(0)
    waiting.append(asyncio.create_task(passwords.hash("another one")))
    await asyncio.sleep(0)
    go_on.set()
    done = await asyncio.gather(*waiting, return_exceptions=True)
    assert [one for one in done if isinstance(one, BusyError)] == []
    assert await passwords.hash("later") == "later"


async def test_at_most_two_passwords_are_worked_on_at_once(
    passwords: Passwords, monkeypatch: pytest.MonkeyPatch
) -> None:
    at_work, most = 0, 0

    def slow(password: str) -> str:
        nonlocal at_work, most
        at_work += 1
        most = max(most, at_work)
        time.sleep(0.05)
        at_work -= 1
        return password

    monkeypatch.setattr(module, "_hash", slow)
    waiting = [asyncio.create_task(passwords.hash(str(one))) for one in range(8)]
    await asyncio.sleep(0.02)
    # The thread of an attempt that nobody waits for any more still counts.
    waiting[0].cancel()
    await asyncio.gather(*waiting, return_exceptions=True)
    assert most == 2
