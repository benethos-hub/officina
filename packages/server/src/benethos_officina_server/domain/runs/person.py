"""What a person had to do with a run of a console.

The coordinator may change some things only when a person asks for it who may change
them: the owner of the project. The server reads from what is stored whether the owner
took part, and which addresses, names of files and other words stood before the owner.
What another user wrote, or was told, counts for nothing here. When another user took
part in the run too, only what stood before the owner in this run counts.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.rights import Right, has_right_at
from benethos_officina_server.shared.runs import Run

# What the coordinator is told that wants to change something by itself, or for somebody
# who may not do it, and that wants to change more than the owner named.
_NOBODY_ASKED: Final = (
    "No person asked for this in this run. Suggest it in your answer."
)
_NOT_THE_OWNER: Final = (
    "Only the owner of the project can have this changed, and the owner took no part in"
    " this run. Say so in your answer."
)
_NOT_NAMED: Final = (
    "{who} has not named this {what}{where}. Ask with ask_above and name it. One"
    " question can name several {what}s."
)


@dataclass(frozen=True)
class Person:
    """The part that the owner of the project had in one run of a console."""

    # Whether the owner began the run, wrote to the coordinator while it worked, or
    # answered a question of it.
    took_part: bool
    # What the person wrote, and what of the coordinator the person has read.
    texts: tuple[str, ...]
    # Those of them that belong to this run: what the person wrote in it, the questions
    # that were answered in it, and the answer that its task replies to.
    of_this_run: tuple[str, ...] = ()
    # Whether another user took part too, or alone.
    others: bool = False

    @property
    def who(self) -> str:
        """The words for the owner. With others in the run "the person" is not clear."""
        return "The owner of the project" if self.others else "The person"

    @property
    def where(self) -> str:
        """The words for the texts that count, to stand behind ``who`` has not done."""
        return " in this run" if self.others else ""

    @property
    def _counting(self) -> tuple[str, ...]:
        """The texts in which something can be named.

        With the owner alone in the run these are the texts of earlier runs too. With
        another user in it they are those of this run.
        """
        return self.of_this_run if self.others else self.texts

    def why_not(self) -> str | None:
        """Say why nothing can be changed for anybody in this run, or ``None``."""
        if self.took_part:
            return None
        return _NOT_THE_OWNER if self.others else _NOBODY_ASKED

    def why_not_this(self, what: str, name: str) -> str | None:
        """Say why a thing cannot be changed that has to be named, or ``None``."""
        if self.named(name):
            return None
        return _NOT_NAMED.format(who=self.who, what=what, where=self.where)

    def saw(self, address: str) -> bool:
        """Say whether an address stands in a text that counts, not as a part of one."""
        wanted = _plain(address)
        return any(wanted in _addresses_in(text) for text in self._counting)

    def named(self, name: str) -> bool:
        """Say whether a file or a link is named in a text that counts, as a whole word.

        Capital letters make no difference. A path that ends with the name is no such
        word, since it can lead to another file.
        """
        word = re.compile(
            rf"(?<![\w./\\-]){re.escape(name)}(?![\w-]|\.[\w-])", re.IGNORECASE
        )
        return any(word.search(text) for text in self._counting)

    def read(self, words: str) -> bool:
        """Say whether these words stand in a text of this run, one behind the other.

        White space, capital letters, a full stop at the end and the marks of Markdown
        at the start of a line make no difference.
        """
        wanted = _words(words).rstrip(".")
        if not wanted:
            return False
        whole = re.compile(rf"(?<!\w){re.escape(wanted)}(?!\w)")
        return any(whole.search(_words(text)) for text in self.of_this_run)


async def person_in(data: Transaction, run: Run, agent_id: UUID) -> Person:
    """Return what the owner had to do with a run. ``agent_id`` is its coordinator.

    The owner is the one of this moment.
    """
    owns = await _owner_of(data, run)
    said = await data.taking_part.said_to(agent_id)
    of_owner = [one for one in said if owns(one.by)]
    began = owns(run.entered_by_id)
    others = len(of_owner) < len(said) or (
        run.entered_by == Author.PERSON and not began
    )
    now: list[str | None] = [text for one in of_owner for text in one.texts]
    line = await data.runs.of_thread(run.thread_id)
    texts = [
        # The server wrote the task of a run that folds.
        one.task if one.folds_to is None else one.keep
        for one in line
        if owns(one.entered_by_id) and one.place <= run.place
    ]
    answer = await _newest_answer(data, line, run, owns)
    texts.append(answer)
    if began:
        # The task can be a yes to what the coordinator asked at the end.
        now += [run.task, answer]
    return Person(
        took_part=began or bool(of_owner),
        texts=_given(texts + now),
        of_this_run=_given(now),
        others=others,
    )


async def _owner_of(data: Transaction, run: Run) -> Callable[[UUID | None], bool]:
    """Return what says whether a user may change the project of a run."""
    found = None if run.project_id is None else await data.projects.one(run.project_id)

    def owns(by: UUID | None) -> bool:
        if by is None or found is None:
            return False
        return bool(has_right_at(by, Right.OWN, found.place_for(by)))

    return owns


async def _newest_answer(
    data: Transaction,
    line: Sequence[Run],
    run: Run,
    owns: Callable[[UUID | None], bool],
) -> str | None:
    """Return the newest answer before a run, when it was for nobody but the owner.

    A short yes of the owner can mean something else when the answer was for another
    user. An answer to notices was for everybody who led to it.
    """
    newest = await data.conversations.newest_answered(run.thread_id, run.place)
    if newest is None:
        return None
    (answered,) = (one for one in line if one.place == newest.place)
    if answered.entered_by == Author.PERSON:
        users = await data.taking_part.users_in(answered.id)
    else:
        users = await data.taking_part.users_until(run.thread_id, answered.place)
    return newest.answer if all(owns(one) for one in users) else None


def _given(texts: list[str | None]) -> tuple[str, ...]:
    return tuple(text for text in texts if text)


# A quotation, a heading and an entry of a list.
_MARKS = re.compile(
    r"^[ \t]*(?:>[ \t]*)*(?:(?:#{1,6}|[-*+]|\d+[.)])[ \t]+)?", re.MULTILINE
)


def is_mark(text: str) -> bool:
    """Say whether a text is empty or nothing but such a mark."""
    return _MARKS.fullmatch(text) is not None


def begins_with_mark(line: str) -> bool:
    """Say whether a line begins with such a mark, and not with a word."""
    return _MARKS.sub("", line, count=1) != line.lstrip(" \t")


def _words(text: str) -> str:
    return " ".join(_MARKS.sub("", text).split()).casefold()


# What stands around an address in a text and is no part of one.
_BETWEEN = re.compile(r"[\s<>\"'`|\u00ab\u00bb\u2013\u2014\u2018-\u201f\u2026]+")
_BEFORE = "([{*"
_BEHIND = ".,;:!?)]}*"
# How many marks are taken off the end of an address. Each one costs as much as the
# address is long.
_MOST_BEHIND = 20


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
    """Return a word, and the word without each of the last marks at its end.

    A sentence can end behind an address, and an address can end with such a mark. With
    more marks than ``_MOST_BEHIND`` it is not found.
    """
    found = {_plain(word)}
    for _ in range(_MOST_BEHIND):
        if not word or word[-1] not in _BEHIND:
            break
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
