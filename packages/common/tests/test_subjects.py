"""The subjects are built from safe tokens and can be read back."""

from __future__ import annotations

from collections.abc import Callable
from inspect import getmembers, isfunction, signature
from uuid import UUID

import pytest

from benethos_officina_common.messaging import subjects
from benethos_officina_common.messaging.subjects import (
    SubjectError,
    all_events,
    events_of_agent,
    run_and_agent,
)

RUN = UUID("11111111-1111-4111-8111-111111111111")
AGENT = UUID("aaaaaaaa-2222-4222-8222-222222222222")


def test_the_subjects_begin_with_the_default_prefix() -> None:
    assert events_of_agent(RUN, AGENT) == f"officina.events.{RUN}.{AGENT}"
    assert all_events() == "officina.events.>"


def test_the_subjects_begin_with_the_given_prefix() -> None:
    assert events_of_agent(RUN, AGENT, "t1") == f"t1.events.{RUN}.{AGENT}"
    assert all_events("t1") == "t1.events.>"


# The functions that take the prefix alone, and what follows it in their subject.
ENDS: dict[Callable[..., str], str] = {
    subjects.all_events: "events.>",
    subjects.all_tasks: "tasks.>",
    subjects.begin_turn: "server.turns.begin",
    subjects.give_turn_back: "server.turns.give_back",
    subjects.copy_closed: "server.copies.closed",
    subjects.brought_in: "server.results.brought_in",
    subjects.begin_pack: "server.packs.begin",
    subjects.save_pack: "server.packs.save",
    subjects.pack_failed: "server.packs.failed",
    subjects.start_found: "server.runs.start_found",
    subjects.add_step: "server.steps.add",
    subjects.read_steps: "server.steps.read",
    subjects.begin_anew: "server.steps.begin_anew",
    subjects.find_page: "server.pages.find",
    subjects.spawn_agent: "server.agents.spawn",
    subjects.send_message: "server.agents.message",
    subjects.ask_verdict: "server.verdicts.ask",
    subjects.ask_console: "server.console.ask",
    subjects.ask_memory: "server.memory.ask",
    subjects.ask_credential: "server.credentials.ask",
    subjects.save_file: "server.files.save",
    subjects.report_file: "server.files.report",
    subjects.list_files: "server.files.list",
    subjects.load_skill: "server.skills.load",
    subjects.read_skill: "server.skills.read",
    subjects.read_file: "server.files.read",
    subjects.show_sign: "server.signs.show",
    subjects.show_worker: "server.signs.worker",
}


def test_each_subject_is_in_the_table_and_differs_from_the_others() -> None:
    """Two that are the same would send a request to the wrong answer."""
    found = {
        build
        for _, build in getmembers(subjects, isfunction)
        if list(signature(build).parameters) == ["prefix"]
    }
    # The name of the stream is no subject.
    assert found == set(ENDS) | {subjects.tasks_stream}
    assert len({build() for build in found}) == len(found)


@pytest.mark.parametrize(("build", "end"), ENDS.items())
def test_the_subjects_of_a_turn(build: Callable[..., str], end: str) -> None:
    assert build() == f"officina.{end}"
    assert build("t1") == f"t1.{end}"
    with pytest.raises(SubjectError):
        build("t.1")


def test_the_subject_of_the_tasks_names_the_pool() -> None:
    assert subjects.tasks_of_pool() == "officina.tasks.default"
    assert subjects.tasks_of_pool("large", "t1") == "t1.tasks.large"
    with pytest.raises(SubjectError):
        subjects.tasks_of_pool("a.b")


def test_the_stream_of_tasks_is_named_after_a_prefix_of_its_own() -> None:
    assert subjects.tasks_stream() == "TASKS"
    assert subjects.tasks_stream("t1") == "TASKS_t1"
    with pytest.raises(SubjectError):
        subjects.tasks_stream("a.b")


def test_run_and_agent_are_read_back() -> None:
    assert run_and_agent(events_of_agent(RUN, AGENT)) == (RUN, AGENT)
    assert run_and_agent(events_of_agent(RUN, AGENT, "t1"), "t1") == (RUN, AGENT)


@pytest.mark.parametrize("prefix", ["", "a.b", "a*", ">", "a b", "a\tb", "a\n", "\x00"])
def test_a_prefix_that_is_no_token_is_refused(prefix: str) -> None:
    for build in (all_events, subjects.begin_turn):
        with pytest.raises(SubjectError):
            build(prefix)
    with pytest.raises(SubjectError):
        events_of_agent(RUN, AGENT, prefix)


@pytest.mark.parametrize(
    "subject",
    [
        "",
        "officina.server.turns.begin",
        f"t1.events.{RUN}.{AGENT}",
        f"officina.events.{RUN}",
        f"officina.events.{RUN}.{AGENT}.more",
        f"officina.events.{RUN}.name",
        f"officina.events.{RUN}.{str(AGENT).upper()}",
    ],
)
def test_a_subject_without_run_and_agent_is_refused(subject: str) -> None:
    with pytest.raises(SubjectError):
        run_and_agent(subject)
