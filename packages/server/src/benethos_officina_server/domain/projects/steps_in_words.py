"""Tell what happened in a run step by step, for a person who takes its project along.

What only says that something begins or waits is left out, and so is what another step
says already. The file with every event has all of it.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any, Final, TypeAlias
from uuid import UUID

from benethos_officina_common.messaging.events import Event
from benethos_officina_server.domain import times
from benethos_officina_server.domain.archives import quoted
from benethos_officina_server.domain.projects.thread_in_words import (
    BELOW,
    in_one_line,
    in_words,
    listed,
    name_of,
    when,
)
from benethos_officina_server.domain.runs.pausing import WHY_PAUSED
from benethos_officina_server.shared.records import Agent, RunOfThread, StoredEvent

# What an event holds, in the form of the API and without its secrets.
Held: TypeAlias = Mapping[str, Any]

# So many characters of a call and of its result stand in its line.
_LONGEST: Final = 160
_CUT: Final = "(The end was cut off before it was stored.)"
# The tool that asks the level above or a person. Question and answer stand as a whole.
_ASKS: Final = "ask_above"
_WENT_ON: Final = {
    "worker_lost": "went on after its worker was lost",
    "worker_stopped": "went on after its worker was stopped",
    "pause_over": "went on after its pause",
}
# What is told of an event, and which of its texts stands below that.
_TOLD: Final[dict[str, tuple[str, str | None]]] = {
    "agent_started": ("started with the model {model}. Its task", "task"),
    "branch_stored": ("stored its work in the branch `{branch}` at `{commit}`", None),
    "branch_left": ("left out the branch `{branch}` of an agent below it", None),
    "branch_pushed": ("pushed the branch `{branch}` to the remote", None),
    "copy_kept": ("left its workplace at the worker, in the folder `{folder}`", None),
    "message_taken": ("got a message from {by}", "text"),
    "message_not_taken": ("ended before a message from {by} came", "text"),
    "agent_reminded": ("was reminded before it ended", "text"),
    "compaction_failed": ("kept its whole history. It was not compacted", "reason"),
    "compaction_not_done": ("ended before its history was compacted", None),
    "agent_paused": ("paused with {error}, since {why}", "message"),
    "agent_failed": ("failed with {error}", "message"),
}


class Steps:
    """Tells the events of one run, in their order.

    It holds what it tells until the run is over. That is a small part of the events.
    """

    def __init__(self, run: RunOfThread, agents: Sequence[Agent]) -> None:
        self._names = _names(agents)
        self._told = [_head(run, agents, self._names)]
        self._day: date | None = None
        # The places of the calls that got no result yet.
        self._waiting: dict[tuple[UUID, str], int] = {}
        # What each agent wrote last.
        self._wrote: dict[UUID, str] = {}

    def add(self, stored: StoredEvent, held: Held) -> None:
        """Take in the next event. ``held`` is its data without the secrets."""
        event = stored.event
        match event.kind:
            case "tool_called":
                at = self._tell(event, _called(held))
                self._waiting[event.agent_id, held["call_id"]] = at
            case "tool_returned":
                self._return(stored, held)
            case "model_responded" if held["text"]["text"].strip():
                self._tell(event, f"wrote:{_below(held['text'])}")
                self._wrote[event.agent_id] = held["text"]["text"].strip()
            case "agent_compacted":
                said = "goes on from a summary of its history"
                self._tell(event, said + self._unless_known(event, held["summary"]))
            case "agent_finished":
                self._tell(
                    event, "finished" + self._unless_known(event, held["result"])
                )
            case "command_checked" if _decides(held):
                self._tell(event, _verdict(stored, held))
            case "agent_went_on" if held["reason"] in _WENT_ON:
                self._tell(event, f"{_WENT_ON[held['reason']]}.")
            case kind if kind in _TOLD:
                said, below = _TOLD[kind]
                said = said.format(**_words(stored, held))
                end = "." if below is None else f":{_below(held[below])}"
                self._tell(event, said + end)

    def ended(self) -> str:
        """Return all steps as Markdown. No event follows."""
        for at in self._waiting.values():
            self._told[at] += f"\n\n{BELOW}There is no result.\n"
        if self._day is None:
            self._told.append("\nNothing has happened in it.")
        return "\n".join(self._told).rstrip() + "\n"

    def _tell(self, event: Event, said: str) -> int:
        """Add a step and return its place."""
        here = times.of_this_machine(event.time)
        if here.date() != self._day:
            self._day = here.date()
            # A step with a text below it has an empty line behind it already.
            gap = "" if self._told[-1].endswith("\n") else "\n"
            self._told.append(f"{gap}## {self._day.isoformat()}\n")
        who = self._names.get(event.agent_id, "an agent")
        self._told.append(f"- {here:%H:%M:%S} **{who}** {said}")
        return len(self._told) - 1

    def _return(self, stored: StoredEvent, held: Held) -> None:
        """Put a result behind its call."""
        event = stored.event
        at = self._waiting.pop((event.agent_id, held["call_id"]), None)
        if at is None:
            at = self._tell(event, f"used {held['tool']}.")
        self._told[at] += _result(stored, held)

    def _unless_known(self, event: Event, text: Held) -> str:
        """Return a text of an agent, unless it wrote the same just before."""
        known = text["text"].strip() in ("", self._wrote.get(event.agent_id))
        return "." if known else f":{_below(text)}"


def _head(run: RunOfThread, agents: Sequence[Agent], names: Mapping[UUID, str]) -> str:
    said = [f"State: {in_words(run.state)}", f"Entered on {when(run.opened_at)}"]
    for one in agents:
        above = "" if one.parent_id is None else f", for {names[one.parent_id]}"
        said.append(
            f"{names[one.id]}{above}: {in_words(one.state)},"
            f" {one.input_tokens} tokens in and {one.output_tokens} out"
        )
    return f"# Run {run.place} of {in_one_line(run.thread)}\n\n{listed(said)}"


def _names(agents: Sequence[Agent]) -> dict[UUID, str]:
    """Name each agent by its type, with a number when there are several of it."""
    of_type = Counter(one.type.name for one in agents)
    seen: Counter[str] = Counter()
    names = {}
    for one in agents:
        name = one.type.name
        seen[name] += 1
        names[one.id] = name if of_type[name] == 1 else f"{name} {seen[name]}"
    return names


def _words(stored: StoredEvent, held: Held) -> dict[str, Any]:
    """Return what the sentence on an event can name."""
    words = {**held, "by": name_of(stored.by_user)}
    if stored.event.kind == "agent_paused":
        words["why"] = WHY_PAUSED[held["reason"]]
    return words


def _called(held: Held) -> str:
    arguments = held["arguments"]
    if held["tool"] == _ASKS:
        return f"asked:\n\n{quoted(_question(arguments['text']), BELOW)}"
    short = _short(arguments["text"])
    return f"used {held['tool']} with {short}." if short else f"used {held['tool']}."


def _question(arguments: str) -> str:
    """Return the words of a question. Arguments that were cut are no JSON any more."""
    try:
        asked = json.loads(arguments)
        return f"{asked['question']}\n\nWhat it tried: {asked['tried']}"
    except (ValueError, KeyError, TypeError):
        return arguments


def _result(stored: StoredEvent, held: Held) -> str:
    result = held["result"]
    if held["tool"] == _ASKS:
        by = "" if stored.by_user is None else f" of {name_of(stored.by_user)}"
        return f"\n\n{BELOW}The answer{by}:{_below(result)}"
    how = "It gave" if held["succeeded"] else "It failed:"
    return f" {how} {_short(result['text']) or 'nothing'}"


def _decides(held: Held) -> bool:
    """Say whether a check is worth a step. Most commands pass without a word."""
    return bool(held["stage"] == "person" or held["verdict"] == "refuse")


def _verdict(stored: StoredEvent, held: Held) -> str:
    person = held["stage"] == "person"
    who = name_of(stored.by_user) if person else f"the {held['stage']}"
    did = "allowed" if held["verdict"] == "allow" else "refused"
    reason = _short(held["reason"]["text"])
    return f"had its command {did} by {who}" + (f": {reason}" if reason else ".")


def _short(text: str) -> str:
    """Return the begin of a text in one line."""
    line = " ".join(text.split())
    if len(line) > _LONGEST:
        line = f"{line[:_LONGEST].rstrip()}…"
    return "`{}`".format(line.replace("`", "'")) if line else ""


def _below(text: Held) -> str:
    """Quote a text of an event below its step."""
    cut = f"\n\n{BELOW}{_CUT}" if text["cut"] else ""
    return f"\n\n{quoted(text['text'], BELOW)}{cut}\n"
