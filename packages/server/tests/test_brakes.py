"""Whoever guesses passwords has to wait, and nobody gets around it."""

from __future__ import annotations

import pytest

from benethos_officina_server.domain.users import brakes as module
from benethos_officina_server.domain.users.brakes import (
    Brakes,
    BusyError,
    TooManyTriesError,
)

MINUTE = 60.0


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def brakes(clock: Clock) -> Brakes:
    return Brakes(clock)


def _try(brakes: Brakes, address: str, name: str, *, right: bool = False) -> None:
    with brakes.trying(address, name) as this_try:
        this_try.right = right


def _seconds(brakes: Brakes, address: str, name: str) -> int:
    with pytest.raises(TooManyTriesError) as refused:
        _try(brakes, address, name, right=True)
    return refused.value.seconds


def test_ten_wrong_tries_close_the_sign_in_for_an_address(
    brakes: Brakes, clock: Clock
) -> None:
    for number in range(10):
        _try(brakes, "one", f"name {number}")
    assert _seconds(brakes, "one", "another name") == 15 * MINUTE
    _try(brakes, "two", "another name", right=True)
    clock.now += 15 * MINUTE - 1
    assert _seconds(brakes, "one", "another name") == 1
    clock.now += 1
    _try(brakes, "one", "another name", right=True)


def test_ten_wrong_tries_let_a_name_wait_for_a_minute(
    brakes: Brakes, clock: Clock
) -> None:
    for number in range(10):
        _try(brakes, f"address {number}", "ada")
    assert _seconds(brakes, "another address", "ada") == MINUTE
    _try(brakes, "another address", "bob", right=True)
    clock.now += MINUTE
    _try(brakes, "another address", "ada", right=True)


def test_wrong_tries_are_forgotten_after_a_quarter_of_an_hour(
    brakes: Brakes, clock: Clock
) -> None:
    for number in range(9):
        _try(brakes, "one", f"name {number}")
    clock.now += 15 * MINUTE
    for number in range(9):
        _try(brakes, "one", f"name {number}")
    _try(brakes, "one", "ada", right=True)


def test_a_right_try_does_not_clear_the_wrong_ones(brakes: Brakes) -> None:
    for number in range(9):
        _try(brakes, "one", f"name {number}")
        _try(brakes, "one", "ada", right=True)
    _try(brakes, "one", "the last name")
    assert _seconds(brakes, "one", "ada") > MINUTE


def test_no_more_than_ten_tries_are_under_way_at_once(brakes: Brakes) -> None:
    under_way = [brakes.trying(f"address {number}", "ada") for number in range(10)]
    begun = [one.__enter__() for one in under_way]
    assert _seconds(brakes, "another address", "ada") == 1
    for one, trying in zip(begun, under_way, strict=True):
        one.right = True
        trying.__exit__(None, None, None)
    _try(brakes, "another address", "ada", right=True)


def test_a_try_that_ends_in_an_error_counts_as_wrong(brakes: Brakes) -> None:
    for number in range(10):
        with pytest.raises(OSError), brakes.trying("one", f"name {number}"):
            raise OSError
    assert _seconds(brakes, "one", "ada") == 15 * MINUTE


def test_a_try_that_found_no_place_is_none(brakes: Brakes) -> None:
    for _ in range(20):
        with pytest.raises(BusyError), brakes.trying("one", "ada"):
            raise BusyError(5)
    _try(brakes, "one", "ada", right=True)


def test_what_is_refused_counts_for_neither_side(brakes: Brakes) -> None:
    for number in range(10):
        _try(brakes, f"address {number}", "ada")
    for _ in range(20):
        assert _seconds(brakes, "one", "ada") == MINUTE
    _try(brakes, "one", "bob", right=True)


def test_made_up_names_fill_no_memory_and_free_nobody(
    brakes: Brakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_MOST_KEPT", 20)
    for number in range(10):
        _try(brakes, f"address {number}", "ada")
    for number in range(100):
        _try(brakes, f"other address {number}", f"name {number}")
    assert len(brakes._names._kept) == 20
    assert _seconds(brakes, "one", "ada") == MINUTE


def test_what_is_kept_has_a_hard_end(
    brakes: Brakes, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_MOST_KEPT", 3)
    for name in ("ada", "bob", "cid"):
        for number in range(10):
            _try(brakes, f"address {name} {number}", name)
        clock.now += 1
    # Every name waits. The one whose wait ends first makes room.
    _try(brakes, "one", "dan", right=True)
    assert set(brakes._names._kept) == {"bob", "cid", "dan"}
    under_way = [brakes.trying(f"address {number}", "x") for number in range(3)]
    for trying in under_way:
        trying.__enter__()
    # Every address is at work, so there is no room for a fourth.
    assert _seconds(brakes, "another address", "y") == 1
    assert len(brakes._addresses._kept) == 3
    for trying in under_way:
        trying.__exit__(None, None, None)
    _try(brakes, "another address", "y", right=True)
