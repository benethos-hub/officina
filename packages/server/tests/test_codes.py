"""Codes of an app follow the time, and wrong ones make a user wait."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from benethos_officina_server.data.sealing import Seal
from benethos_officina_server.domain.users.brakes import CodeBrake, TooManyTriesError
from benethos_officina_server.domain.users.codes import (
    address_for_app,
    as_text,
    from_text,
    new_recovery_code,
    new_secret,
    read_recovery_code,
    step_of,
)

# The secret and two of the times of RFC 6238, with the last six digits of its codes.
SECRET = b"12345678901234567890"
KNOWN = [(59, "287082"), (1111111109, "081804")]


@pytest.mark.parametrize(("seconds", "code"), KNOWN)
def test_a_code_is_that_of_the_standard(seconds: int, code: str) -> None:
    now = datetime.fromtimestamp(seconds, UTC)
    step = seconds // 30
    assert step_of(SECRET, code, now) == step
    assert step_of(SECRET, f" {code[:3]} {code[3:]} ", now) == step
    # One step to each side counts, and no further one.
    for steps, right in ((-1, True), (1, True), (-2, False), (2, False)):
        found = step_of(SECRET, code, now + timedelta(seconds=30 * steps))
        assert (found == step) is right
    # A step that was used does not count again.
    assert step_of(SECRET, code, now, after=step) is None
    assert step_of(SECRET, code, now, after=step - 1) == step


@pytest.mark.parametrize("typed", ["", "28708", "2870822", "28708a", "２８７０８２"])
def test_what_is_no_code_is_wrong(typed: str) -> None:
    assert step_of(SECRET, typed, datetime.fromtimestamp(59, UTC)) is None


def test_an_app_reads_its_secret_from_the_address() -> None:
    secret = new_secret()
    assert from_text(as_text(secret)) == secret
    address = address_for_app(secret, "Ada L\u00f6w")
    assert address.startswith("otpauth://totp/Officina:Ada%20L%C3%B6w?")
    assert f"secret={as_text(secret)}" in address


def test_a_recovery_code_can_be_typed_loosely() -> None:
    code = new_recovery_code()
    assert len(code) == 17
    read = read_recovery_code(code)
    assert read == code.replace("-", "")
    assert read_recovery_code(f" {code.lower().replace('-', ' ')} ") == read
    assert read_recovery_code("ilo00-00000-00000") == "110000000000000"
    for typed in ("", code[:-1], code + "1", "U" * 15, "\u0130" * 15):
        assert read_recovery_code(typed) is None


def test_a_hash_needs_the_key() -> None:
    seal = Seal(b"k" * 32)
    made = seal.digest("a text", "one purpose")
    assert made == Seal(b"k" * 32).digest("a text", "one purpose")
    assert made != seal.digest("a text", "another purpose")
    assert made != seal.digest("another text", "one purpose")
    assert made != Seal(b"l" * 32).digest("a text", "one purpose")


class Time:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def _wrong(brake: CodeBrake, user: object, times: int = 5) -> None:
    for _ in range(times):
        with brake.trying(user):  # type: ignore[arg-type]
            pass


def _wait(brake: CodeBrake, user: object) -> int:
    with pytest.raises(TooManyTriesError) as waits, brake.trying(user):  # type: ignore[arg-type]
        pass
    return waits.value.seconds


def test_the_wait_grows_with_each_round_up_to_a_day() -> None:
    clock, user, other = Time(), uuid4(), uuid4()
    brake = CodeBrake(clock)
    waits = []
    for _ in range(14):
        _wrong(brake, user)
        waits.append(_wait(brake, user))
        clock.now += waits[-1]
    assert waits[:4] == [60, 120, 240, 480]
    assert waits[10:] == [61440, 86400, 86400, 86400]
    # Nobody else waits.
    with brake.trying(other) as one:
        one.right = True


def test_a_right_code_clears_nothing() -> None:
    clock, user = Time(), uuid4()
    brake = CodeBrake(clock)
    _wrong(brake, user, 4)
    with brake.trying(user) as one:
        one.right = True
    # It was the fifth try, and none is waited for after a right one.
    _wrong(brake, user, 1)
    assert _wait(brake, user) == 60
    clock.now += 60
    # A day without a wrong code takes one round back.
    clock.now += 24 * 60 * 60
    _wrong(brake, user)
    assert _wait(brake, user) == 60
    brake.forget(user)
    _wrong(brake, user, 4)


def _right(brake: CodeBrake, user: object) -> None:
    with brake.trying(user) as one:  # type: ignore[arg-type]
        one.right = True


def test_the_count_ages_for_a_user_who_shows_right_codes_each_day() -> None:
    clock, user = Time(), uuid4()
    brake = CodeBrake(clock)
    _wrong(brake, user, 4)
    for _ in range(3):
        clock.now += 19 * 60 * 60
        _right(brake, user)
        clock.now += 5 * 60 * 60
        _right(brake, user)
    _wrong(brake, user, 4)
    # Another one is still taken.
    _right(brake, user)


def test_a_right_code_leaves_the_day_of_a_wrong_one_that_began_meanwhile() -> None:
    clock, user = Time(), uuid4()
    brake = CodeBrake(clock)
    _wrong(brake, user, 3)
    clock.now += 23 * 60 * 60
    with brake.trying(user) as one:
        one.right = True
        clock.now += 1
        _wrong(brake, user, 1)
    # That is a day after the first three, and an hour after the last one.
    clock.now += 60 * 60
    _wrong(brake, user, 1)
    assert _wait(brake, user) == 60
