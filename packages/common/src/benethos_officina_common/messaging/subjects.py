"""The subjects of NATS that a worker and the server use.

A subject is a row of tokens with a dot between two of them. The first
token is the prefix. It keeps the subjects of one system apart from those
of another on the same server of NATS.
"""

from __future__ import annotations

import re
from uuid import UUID

DEFAULT_PREFIX = "officina"
# The consumer of the stream of tasks that all workers share.
TASK_CONSUMER = "workers"

_FORBIDDEN = re.compile(r"[.*>\s\x00]")


class SubjectError(ValueError):
    """A token or a subject does not have the form it needs."""


def _token(text: str) -> str:
    if not text:
        raise SubjectError("a token of a subject is empty")
    if _FORBIDDEN.search(text):
        raise SubjectError(
            "a token of a subject holds a dot, a wildcard, white space or a null"
            " character"
        )
    return text


def prefix_of_subjects(text: str) -> str:
    """Return the prefix of a setting. Raise ``SubjectError`` for a wrong one."""
    return _token(text)


def events_of_agent(run_id: UUID, agent_id: UUID, prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the events of one agent of one run."""
    return f"{_token(prefix)}.events.{run_id}.{agent_id}"


def all_events(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the pattern that the events of every agent match."""
    return f"{_token(prefix)}.events.>"


def tasks_for_workers(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the tasks. All workers share them."""
    return f"{_token(prefix)}.tasks.default"


def all_tasks(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the pattern that every task matches."""
    return f"{_token(prefix)}.tasks.>"


def tasks_stream(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the name of the stream that keeps the tasks."""
    return "TASKS" if prefix == DEFAULT_PREFIX else f"TASKS_{_token(prefix)}"


def agent_stopped(agent_id: UUID, prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject on which the worker of an agent hears that it was stopped.

    The message is empty, since the subject says it all. No stream keeps it. A worker
    that misses it learns of the stop with its next request.
    """
    return f"{_token(prefix)}.workers.stopped.{agent_id}"


def begin_turn(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request to begin a turn."""
    return f"{_token(prefix)}.server.turns.begin"


def give_turn_back(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request to end a turn before its end."""
    return f"{_token(prefix)}.server.turns.give_back"


def copy_closed(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request that says a working copy is closed."""
    return f"{_token(prefix)}.server.copies.closed"


def brought_in(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request that says what became of a result."""
    return f"{_token(prefix)}.server.results.brought_in"


def begin_pack(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request to begin the pack of a repository."""
    return f"{_token(prefix)}.server.packs.begin"


def tell_states(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject on which a worker names the branches and the tags."""
    return f"{_token(prefix)}.server.packs.states"


def save_pack(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject on which a worker hands over a part of a pack."""
    return f"{_token(prefix)}.server.packs.save"


def pack_failed(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request that says why there is no pack."""
    return f"{_token(prefix)}.server.packs.failed"


def start_found(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request that says where a run starts."""
    return f"{_token(prefix)}.server.runs.start_found"


def add_step(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request to store a step."""
    return f"{_token(prefix)}.server.steps.add"


def read_steps(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request for a page of steps."""
    return f"{_token(prefix)}.server.steps.read"


def begin_anew(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject on which a worker asks what an agent begins with now."""
    return f"{_token(prefix)}.server.steps.begin_anew"


def find_page(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the question whether a run has found a page."""
    return f"{_token(prefix)}.server.pages.find"


def spawn_agent(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request to spawn an agent."""
    return f"{_token(prefix)}.server.agents.spawn"


def send_message(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of a message to another agent."""
    return f"{_token(prefix)}.server.agents.message"


def ask_verdict(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request for a verdict on a command."""
    return f"{_token(prefix)}.server.verdicts.ask"


def ask_console(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of what a coordinator asks of the server."""
    return f"{_token(prefix)}.server.console.ask"


def ask_memory(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of what an agent asks of the memory."""
    return f"{_token(prefix)}.server.memory.ask"


def ask_credential(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request for the credential of a remote."""
    return f"{_token(prefix)}.server.credentials.ask"


def save_file(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request to save a part of a file."""
    return f"{_token(prefix)}.server.files.save"


def report_file(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the report that a file was saved on a disk."""
    return f"{_token(prefix)}.server.files.report"


def list_files(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the question which files a project has."""
    return f"{_token(prefix)}.server.files.list"


def load_skill(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request that loads a skill."""
    return f"{_token(prefix)}.server.skills.load"


def read_skill(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request for a part of a file of a skill."""
    return f"{_token(prefix)}.server.skills.read"


def read_file(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the request for a part of a file."""
    return f"{_token(prefix)}.server.files.read"


def show_sign(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the signs of running requests. No stream keeps them."""
    return f"{_token(prefix)}.server.signs.show"


def show_worker(prefix: str = DEFAULT_PREFIX) -> str:
    """Return the subject of the signs that a worker is there. No stream keeps them."""
    return f"{_token(prefix)}.server.signs.worker"


def run_and_agent(subject: str, prefix: str = DEFAULT_PREFIX) -> tuple[UUID, UUID]:
    """Return the run and the agent that a subject of events names."""
    match subject.split("."):
        case [first, "events", run, agent] if first == _token(prefix):
            try:
                ids = UUID(run), UUID(agent)
            except ValueError:
                pass
            else:
                # UUID reads other spellings too. Only the one that is
                # published counts.
                if events_of_agent(*ids, prefix) == subject:
                    return ids
    raise SubjectError("the subject names no run and agent")
