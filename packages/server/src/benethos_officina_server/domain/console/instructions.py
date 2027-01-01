"""The coordinator changes the instructions of its project when a person asks for it."""

from __future__ import annotations

from benethos_officina_common.forms_of_secrets import secret_in
from benethos_officina_common.messaging.console import ChangeInstructions
from benethos_officina_common.messaging.turns import MAX_INSTRUCTIONS
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.runs.person import (
    NOBODY_ASKED,
    Person,
    begins_with_mark,
    is_mark,
)
from benethos_officina_server.shared.projects import Project


async def change_instructions(
    data: Transaction, project: Project, person: Person, asked: ChangeInstructions
) -> Outcome:
    """Change one passage or add a text at the end, or raise ``NotDoneError``.

    Every agent of every later run gets the instructions. So the exact words have to
    have stood before the person in this run, those that go as well as those that come.
    The answer holds the earlier text, which is stored nowhere else.
    """
    if not person.took_part:
        raise NotDoneError(NOBODY_ASKED)
    # A person can change the project at the same time.
    locked = await data.projects.lock(project.id) or project
    before = locked.instructions.replace("\r\n", "\n")
    new = asked.new.replace("\r\n", "\n").strip()
    if asked.passage is None:
        after = _with_more(before, new)
    else:
        after = _with_other(before, asked.passage.replace("\r\n", "\n").strip(), new)
    if after == before:
        raise NotDoneError("The instructions of the project say this already.")
    _refuse_wrong(person, asked.passage, new, after)
    await data.projects.change(project.id, {"instructions": after})
    text = (
        "The instructions of the project are changed. Every agent that begins from now"
        " on gets them. One that works already may not know of it yet. Tell the person"
        " word for word what you changed."
    )
    text += (
        f" Before that they were:\n\n{before}" if before else " There were none before."
    )
    return Outcome(text, project_id=project.id)


def _with_more(before: str, new: str) -> str:
    if not new:
        raise NotDoneError("There is no text to add.")
    return f"{before.rstrip()}\n\n{new}" if before.strip() else new


def _with_other(before: str, passage: str, new: str) -> str:
    """Return the instructions with a text in the place of a passage."""
    first = before.find(passage)
    if not passage or first < 0:
        raise NotDoneError("The passage does not stand in the instructions.")
    # Places that overlap count too.
    if before.find(passage, first + 1) >= 0:
        raise NotDoneError(
            "The passage stands in the instructions more than once. Give more of the"
            " text around it."
        )
    front, behind = before[:first], before[first + len(passage) :]
    if not _is_whole(front, passage, behind):
        raise NotDoneError(
            "Give the whole sentence or the whole line that would change, and ask the"
            " person with exactly these words. A sentence can go on in the next line."
        )
    return front + new + behind if new else _joined(front, behind)


def _is_whole(front: str, passage: str, behind: str) -> bool:
    """Say whether a passage is made of whole sentences or whole lines.

    A part of a sentence can turn around what the sentence says, and a sentence can go
    over several lines.
    """
    before = front.rstrip(" ")
    above, _, mark = front.rpartition("\n")
    lines = (mark + passage).split("\n")
    begins = (is_mark(mark) and not _goes_on(above, lines[0])) or (
        before != front and before.endswith((".", "!", "?", ":"))
    )
    ends = (behind[:1] in ("", "\n") and not _goes_on(lines[-1], behind[1:])) or (
        behind.startswith(" ") and passage.endswith((".", "!", "?"))
    )
    return begins and ends


def _goes_on(above: str, below: str) -> bool:
    """Say whether a sentence can go on from the last line of a text to the next one.

    It cannot when the line ends like a sentence or is a heading, when the next one is
    empty, and when that begins with a mark of Markdown, as the entry of a list does.
    """
    last = above.rpartition("\n")[2].strip()
    following = below.partition("\n")[0].strip()
    return not (
        not last
        or not following
        or last.startswith("#")
        or last.rstrip("*_`\"')").endswith((".", "!", "?", ":"))
        or begins_with_mark(following)
    )


def _joined(front: str, behind: str) -> str:
    """Put together what stood around a passage that is gone, without a gap."""
    at_start = is_mark(front.rpartition("\n")[2])
    if at_start and behind.startswith(" "):
        # The next sentence takes the place at the start of the line.
        return front + behind.lstrip(" ")
    if not at_start and behind[:1] in ("", "\n"):
        front = front.rstrip(" ")
    begin, end = front.rstrip("\n"), behind.lstrip("\n")
    if not begin or not end:
        return begin + end
    if front == begin and behind == end:
        # The passage was a part of a line.
        return front.rstrip(" ") + " " + behind.lstrip(" ")
    return begin + "\n" * max(len(front) - len(begin), len(behind) - len(end)) + end


def _refuse_wrong(person: Person, passage: str | None, new: str, after: str) -> None:
    if (found := secret_in(new)) is not None:
        raise NotDoneError(
            f"The text seems to hold {found}. Every agent of the project reads it."
        )
    if len(after) > MAX_INSTRUCTIONS:
        raise NotDoneError(
            f"The instructions would have {len(after)} characters. They have at most"
            f" {MAX_INSTRUCTIONS}. Ask the person what can go."
        )
    if passage is not None and not person.read(passage):
        raise NotDoneError(
            "The person has not seen in this run what would go. Ask with ask_above and"
            " give the passage and the new text word for word."
        )
    if new and not person.read(new):
        raise NotDoneError(
            "The person has not seen these words in this run. Ask with ask_above and"
            " give them word for word."
        )
