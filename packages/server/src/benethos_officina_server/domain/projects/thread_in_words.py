"""Tell what was said in a thread, for a person who takes its project along.

Every text goes through ``strike_secrets`` as a whole, before it is quoted or cut. A
part of a secret would not be known by its form any more.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from typing import Final

from benethos_officina_common.forms_of_secrets import strike_secrets
from benethos_officina_common.states import Author, HeldFor, ResultState
from benethos_officina_server.domain import times
from benethos_officina_server.domain.archives import quoted
from benethos_officina_server.shared.messages import MessageOfRun
from benethos_officina_server.shared.notices import Notice
from benethos_officina_server.shared.projects import Thread
from benethos_officina_server.shared.results import StoredResult
from benethos_officina_server.shared.runs import RunOfThread
from benethos_officina_server.shared.users import Named

# A text of a list stands below its line.
BELOW: Final = "  "
_CAME_TO: Final = {
    None: ". It still waits",
    "taken": "",
    "returned": ". It came too late",
}
_HELD: Final = {
    HeldFor.FAILURE: "one failed or was stopped",
    HeldFor.NOTICES: "too many began without a text of a person",
}


def about_thread(thread: Thread) -> str:
    """Return the head of the file of a thread."""
    head = [
        f"Thread `{thread.short}`, {thread.state.value}",
        f"Opened by {_who(thread.opened_by, thread.opened_by_user)} on"
        f" {when(thread.opened_at)}",
    ]
    if thread.from_chat is not None:
        chat = thread.from_chat
        head.append(
            f"It was a chat up to run {chat.after_run} and came into the project on"
            f" {when(chat.moved_at)}"
        )
    if thread.held_for is not None:
        head.append(f"Its next runs wait, since {_HELD[thread.held_for]}")
    if thread.checked_at is not None:
        head.append(f"The coordinator checked its result on {when(thread.checked_at)}")
    if thread.closed_by_user is not None:
        head.append(f"Closed by {name_of(thread.closed_by_user)}")
    if thread.branch is not None:
        head.append(f"Its branch: `{thread.branch}`")
    for result in (thread.taken_before, thread.result):
        if result is not None:
            head += _about_result(result)
    return f"# {in_one_line(thread.title)}\n\n{listed(head)}\n"


def about_run(run: RunOfThread, messages: Sequence[MessageOfRun]) -> str:
    """Return what was said in a run: its task, what came in between and its answer."""
    parts = [f"\n## Run {run.place}", listed(_head_of(run))]
    if run.attachments:
        given = [f"`{one.name}`, version {one.version}" for one in run.attachments]
        parts += ["Files that came with the task:", listed(given)]
    parts += ["### Task", _quote(run.task)]
    if run.notices:
        parts += ["### What the server told it", *map(_notice, run.notices)]
    if messages:
        parts += ["### Messages to its agents", *map(_message, messages)]
    if run.answer is not None:
        parts += ["### Answer", _quote(run.answer)]
    if run.failure is not None:
        parts += ["### Why it failed", f"{run.failure.error}:"]
        parts.append(_quote(run.failure.message))
    if run.files:
        saved = [f"`{one.name}`, version {one.version}" for one in run.files]
        parts += ["### Files that it saved", listed(saved)]
    for name, text in (
        ("What a later run is told of it", run.summary),
        ("The conversation before it, summed up", run.conversation),
    ):
        if text:
            parts += [f"### {name}", _quote(text)]
    return "\n\n".join(parts) + "\n"


def when(time: datetime) -> str:
    """Return a time in the zone of the server, and that zone."""
    here = times.of_this_machine(time)
    # The end of this form is the offset, such as "+01:00".
    return f"{here:%Y-%m-%d %H:%M} (UTC{here.isoformat()[-6:]})"


def name_of(user: Named | None) -> str:
    # The user can be removed since.
    return "a person" if user is None or user.name is None else user.name


def in_one_line(text: str) -> str:
    return " ".join(strike_secrets(text).split())


def in_words(name: str) -> str:
    return name.replace("_", " ")


def listed(items: Iterable[str]) -> str:
    return "\n".join(f"- {one}" for one in items)


def _head_of(run: RunOfThread) -> Iterator[str]:
    by = _who(run.entered_by, run.entered_by_user)
    yield f"Entered by {by} on {when(run.opened_at)}"
    yield f"State: {in_words(run.state)}"
    if run.purpose is not None:
        yield f"What it is for: {in_words(run.purpose)}"
    if run.folds_to is not None:
        yield f"It sums up the runs up to run {run.folds_to}"
    if run.stopped_by_user is not None:
        yield f"Stopped by {name_of(run.stopped_by_user)}"
    if run.start_commit is not None:
        branch = "" if run.start_branch is None else f" on `{run.start_branch}`"
        yield f"Started at the commit `{run.start_commit}`{branch}"
    if run.remote_commit is not None:
        yield f"The remote had `{run.remote_branch}` at `{run.remote_commit}` then"
    if run.branch is not None:
        yield f"Its work: the branch `{run.branch}` at `{run.commit}`"


def _about_result(result: StoredResult) -> Iterator[str]:
    by = result.confirmed_by_user
    if result.taken:
        who = "the coordinator" if by is None else name_of(by)
        runs = "" if result.counts_to is None else f" up to run {result.counts_to}"
        yield f"Its result{runs} was confirmed by {who} on {when(result.asked_at)}"
    # "Not asked" would say of a confirmed result that nobody confirmed it.
    left = result.taken and result.state == ResultState.NOT_ASKED
    became = "not brought in" if left else in_words(result.state)
    yield f"What became of the result: {became}"
    if result.commit is not None:
        yield f"The commit of the result: `{result.commit}`"
    if result.request_to_merge is not None:
        yield f"The request to merge: {in_one_line(result.request_to_merge.address)}"
    if result.reason is not None:
        yield f"The reason: {in_words(result.reason)}"
    if result.said:
        yield f"What the agent said about it: {in_one_line(result.said)}"


def _notice(one: Notice) -> str:
    about = f"run {one.place} of the thread `{one.short}`: {in_words(one.reason)}"
    return f"- {when(one.time)}, {about}\n\n{_quote(one.text, BELOW)}"


def _message(one: MessageOfRun) -> str:
    came_to = _CAME_TO[one.outcome]
    line = f"- {when(one.time)}, {name_of(one.by_user)}{came_to}"
    return f"{line}\n\n{_quote(one.text, BELOW)}"


def _quote(text: str, indent: str = "") -> str:
    return quoted(strike_secrets(text), indent)


def _who(author: Author, user: Named | None) -> str:
    return f"the {author.value}" if author != Author.PERSON else name_of(user)
