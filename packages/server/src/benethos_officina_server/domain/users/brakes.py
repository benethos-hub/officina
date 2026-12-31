"""Slow down whoever guesses a password.

A try is counted from its begin, before the password is checked. So of many tries at the
same time no more are let through than one after the other. A right one does not clear
the wrong ones before it. Whoever has a user of their own could otherwise guess the
password of another one without an end.

The counts are kept in memory. A restart clears them.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import UUID

_MOST_WRONG = 10
_WITHIN = 15 * 60.0
# How long an address is closed, and how long a name waits.
_ADDRESS_WAITS = 15 * 60.0
_NAME_WAITS = 60.0
# How many wrong codes of an app make a user wait, and how long at first.
_ROUND = 5
_FIRST_WAIT = 60.0
_A_DAY = 24 * 60 * 60.0
# By then the wait is a day. More are not counted, so they take no longer to age.
_MOST_ROUNDS = 12
# More are forgotten, the least recent first, so that made-up names fill no memory.
_MOST_KEPT = 10_000

Clock = Callable[[], float]


class TooManyTriesError(Exception):
    """An address or a name has to wait."""

    def __init__(self, seconds: int) -> None:
        super().__init__(f"Too many wrong tries. Try again in {seconds} seconds.")
        self.seconds = seconds


class BusyError(TooManyTriesError):
    """Too many passwords are being checked, whoever sent them. That is no try."""

    def __init__(self, seconds: int) -> None:
        super().__init__(seconds)
        self.args = (f"Many sign in at the moment. Try again in {seconds} seconds.",)


class Try:
    """One try. It counts as wrong until somebody says that it was right."""

    def __init__(self) -> None:
        self.right = False


@dataclass
class _Tries:
    wrong: list[float] = field(default_factory=list)
    at_work: int = 0
    closed_until: float = 0.0


class Brake:
    """Counts the tries for each key, which is an address or a name."""

    def __init__(self, waits: float, clock: Clock = time.monotonic) -> None:
        self._waits = waits
        self._clock = clock
        self._kept: OrderedDict[str, _Tries] = OrderedDict()

    def begin(self, key: str) -> None:
        """Begin a try, or raise ``TooManyTriesError`` while the key has to wait."""
        self._of(key).at_work += 1

    def end(self, key: str, *, wrong: bool) -> None:
        """End a try that was begun."""
        tries = self._kept[key]
        tries.at_work -= 1
        if wrong:
            self._count(tries)

    def _of(self, key: str) -> _Tries:
        now = self._clock()
        tries = self._kept.get(key)
        if tries is None:
            self._forget(now)
            tries = self._kept[key] = _Tries()
        self._kept.move_to_end(key)
        if tries.closed_until > now:
            raise TooManyTriesError(math.ceil(tries.closed_until - now))
        tries.wrong = [one for one in tries.wrong if now - one < _WITHIN]
        if len(tries.wrong) + tries.at_work >= _MOST_WRONG:
            # Those at work can all be wrong. They are done in a moment.
            raise TooManyTriesError(1)
        return tries

    def _count(self, tries: _Tries) -> None:
        now = self._clock()
        tries.wrong.append(now)
        if len(tries.wrong) >= _MOST_WRONG:
            tries.closed_until = now + self._waits
            # After the wait the count begins anew.
            tries.wrong = []

    def _forget(self, now: float) -> None:
        """Make room for one more, or raise ``TooManyTriesError``.

        The least recent key goes that does not wait. When all of them wait, that one
        goes whose wait ends first. One with a try at work stays.
        """
        if len(self._kept) < _MOST_KEPT:
            return
        idle = [key for key, tries in self._kept.items() if not tries.at_work]
        if not idle:
            raise TooManyTriesError(1)
        # The first of several that are equal is the least recent one.
        del self._kept[
            min(idle, key=lambda one: max(self._kept[one].closed_until, now))
        ]


class Brakes:
    """The brake for addresses, the one for names, and one of its own for tokens.

    Every person and every program of one machine can have the same address. With one
    brake for both, a program with an old token would close the sign-in for the persons.
    """

    def __init__(self, clock: Clock = time.monotonic) -> None:
        self._addresses = Brake(_ADDRESS_WAITS, clock)
        self._names = Brake(_NAME_WAITS, clock)
        self._tokens = Brake(_ADDRESS_WAITS, clock)

    def wrong_token(self, address: str) -> None:
        """Count a token that does not hold, or raise ``TooManyTriesError``.

        While an address is closed nothing more is counted. Wrong passwords do not count
        here, and wrong tokens do not count for the sign-in.
        """
        self._tokens.begin(address)
        self._tokens.end(address, wrong=True)

    @contextmanager
    def trying(self, address: str, name_key: str) -> Iterator[Try]:
        """Begin a try from an address for a name, whether or not a user has it.

        Raise ``TooManyTriesError`` while one of the two has to wait. That is no try,
        and neither is one that ends with this error.
        """
        self._addresses.begin(address)
        try:
            self._names.begin(name_key)
        except TooManyTriesError:
            self._addresses.end(address, wrong=False)
            raise
        one = Try()
        wrong = True
        try:
            yield one
        except TooManyTriesError:
            # Something else has to wait: a code of an app, or the next password.
            wrong = False
            raise
        finally:
            wrong = wrong and not one.right
            self._addresses.end(address, wrong=wrong)
            self._names.end(name_key, wrong=wrong)


class CodeBrake:
    """Makes a user wait after wrong codes of an app, twice as long after each round.

    Whoever tries codes knows the password and can come from many addresses. So this
    counts for the user, and a right code clears nothing. The count ages by one round
    for each day without a wrong code.
    """

    def __init__(self, clock: Clock = time.monotonic) -> None:
        self._clock = clock
        # Each of them took a right password. So made-up users do not fill this.
        self._kept: dict[UUID, _WrongCodes] = {}

    @contextmanager
    def trying(self, user_id: UUID) -> Iterator[Try]:
        """Begin to try a code, or raise ``TooManyTriesError`` while the user waits."""
        now = self._clock()
        kept = self._kept.setdefault(user_id, _WrongCodes(last=now))
        if kept.closed_until > now:
            raise TooManyTriesError(math.ceil(kept.closed_until - now))
        days = int((now - kept.last) // _A_DAY)
        since = kept.last + days * _A_DAY
        kept.count, kept.last = max(kept.count - days * _ROUND, 0) + 1, now
        if kept.count % _ROUND == 0:
            rounds = min(kept.count // _ROUND, _MOST_ROUNDS)
            kept.count = rounds * _ROUND
            wait = min(_FIRST_WAIT * 2 ** (rounds - 1), _A_DAY)
            kept.closed_until = now + wait
        one = Try()
        try:
            yield one
        finally:
            if one.right:
                kept.count -= 1
                kept.closed_until = 0.0
                if kept.last == now:
                    # A right code is no wrong one. The days go on from before, unless
                    # a wrong one began meanwhile.
                    kept.last = since

    def forget(self, user_id: UUID) -> None:
        self._kept.pop(user_id, None)


@dataclass
class _WrongCodes:
    last: float
    count: int = 0
    closed_until: float = 0.0
