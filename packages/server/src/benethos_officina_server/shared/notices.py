"""The notices that a console gets, as the server keeps them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.states import Author, NoticeReason
from benethos_officina_server.shared.files import StoredFile


@dataclass(frozen=True)
class NewNotice:
    """What the server tells a console about a thread, not stored yet."""

    # The run of the console that gets it. Missing for one that waits.
    run_id: UUID | None
    # The run that it tells of, which ended or asks.
    about: UUID
    reason: NoticeReason
    # The answer of the run, why it failed, or the question.
    text: str
    # Whether the coordinator is woken for it. Otherwise it waits for the next run of
    # the console and goes along with that one.
    wakes: bool = True


@dataclass(frozen=True, kw_only=True)
class Notice(NewNotice):
    time: datetime
    # The thread of that run: its title, its short form and who opened it.
    thread_id: UUID
    thread: str
    short: str
    opened_by: Author
    # The place of the run that it tells of.
    place: int
    # What the thread saved since the last end that the console was told of.
    files: tuple[StoredFile, ...] = ()
