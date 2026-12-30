"""What a person had to do with a run of a console.

The coordinator may change some things only when a person asks for it. The server reads
from what is stored whether one took part, and which addresses and names of files stood
before that person.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.records import Run

# What the coordinator is told that wants to change something by itself, and that wants
# to change more than the person named.
NOBODY_ASKED: Final = "No person asked for this in this run. Suggest it in your answer."
NOT_NAMED: Final = (
    "The person has not named this {what}. Ask with ask_above and name it. One question"
    " can name several {what}s."
)


@dataclass(frozen=True)
class Person:
    """The part of a person in one run of a console."""

    # Whether a person began the run, wrote to the coordinator while it worked, or
    # answered a question of it.
    took_part: bool
    # What the person wrote, and what of the coordinator the person has read.
    texts: tuple[str, ...]

    def saw(self, address: str) -> bool:
        """Say whether an address stands in one of the texts, and not a part of one."""
        wanted = _plain(address)
        return any(wanted in _addresses_in(text) for text in self.texts)

    def named(self, name: str) -> bool:
        """Say whether the name of a file or a folder stands in a text as a whole word.

        Capital letters make no difference. A path that ends with the name is no such
        word, since it can lead to another file.
        """
        word = re.compile(
            rf"(?<![\w./\\-]){re.escape(name)}(?![\w-]|\.[\w-])", re.IGNORECASE
        )
        return any(word.search(text) for text in self.texts)


async def person_in(data: Transaction, run: Run, agent_id: UUID) -> Person:
    """Return what a person had to do with a run. ``agent_id`` is its coordinator."""
    wrote = await data.person_messages.taken(agent_id)
    answered = await data.calls.answered(agent_id)
    took_part = run.entered_by == Author.PERSON or bool(wrote or answered)
    texts: list[str | None] = [*wrote]
    texts += [text for call in answered for text in (call.question, call.result)]
    if run.thread_id is not None and run.place is not None:
        line = await data.runs.of_thread(run.thread_id)
        texts += [
            one.task
            for one in line
            if one.entered_by == Author.PERSON and (one.place or 0) <= run.place
        ]
        newest = await data.conversations.newest_answered(run.thread_id, run.place)
        texts.append(None if newest is None else newest.answer)
    return Person(took_part, tuple(text for text in texts if text))


# What stands around an address in a text and is no part of one.
_BETWEEN = re.compile(r"[\s<>\"'`|\u00ab\u00bb\u2013\u2014\u2018-\u201f\u2026]+")
_BEFORE = "([{*"
_BEHIND = ".,;:!?)]}*"


def _addresses_in(text: str) -> set[str]:
    """Return what can be an address in a text, each as ``_plain`` writes it."""
    found: set[str] = set()
    for word in _BETWEEN.split(text):
        begin = _SCHEME.search(word)
        # In Markdown a name can stand in front. An address inside of another address
        # is no address of its own.
        if begin and not set(word[: begin.start()]) & set("/?#=&@"):
            word = word[begin.start() :]
        word = word.lstrip(_BEFORE)
        found |= _without_what_follows(word)
    return found


def _without_what_follows(word: str) -> set[str]:
    """Return a word, and the word without each mark at its end.

    A sentence can end behind an address, and an address can end with such a mark.
    """
    found = {_plain(word)}
    while word and word[-1] in _BEHIND:
        word = word[:-1]
        found.add(_plain(word))
    return found


_SCHEME = re.compile(r"https?://", re.IGNORECASE)


def _plain(address: str) -> str:
    """Write an address without its scheme and without a slash at its end.

    People leave both out. Capital letters make no difference in the name of a host.
    """
    begin = _SCHEME.match(address)
    rest = address[begin.end() :] if begin else address
    host = re.split(r"[/?#]", rest, maxsplit=1)[0]
    return (host.lower() + rest[len(host) :]).rstrip("/")
