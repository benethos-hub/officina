"""The subjects are built from safe tokens and can be read back."""

from __future__ import annotations

from uuid import UUID

import pytest

from agent_xt_common.subjects import (
    SubjectError,
    all_events,
    events_of_agent,
    open_run,
    run_and_agent,
)

RUN = UUID("11111111-1111-4111-8111-111111111111")
AGENT = UUID("aaaaaaaa-2222-4222-8222-222222222222")


def test_the_subjects_begin_with_the_default_prefix() -> None:
    assert events_of_agent(RUN, AGENT) == f"axt.events.{RUN}.{AGENT}"
    assert all_events() == "axt.events.>"
    assert open_run() == "axt.server.runs.open"


def test_the_subjects_begin_with_the_given_prefix() -> None:
    assert events_of_agent(RUN, AGENT, "t1") == f"t1.events.{RUN}.{AGENT}"
    assert all_events("t1") == "t1.events.>"
    assert open_run("t1") == "t1.server.runs.open"


def test_run_and_agent_are_read_back() -> None:
    assert run_and_agent(events_of_agent(RUN, AGENT)) == (RUN, AGENT)
    assert run_and_agent(events_of_agent(RUN, AGENT, "t1"), "t1") == (RUN, AGENT)


@pytest.mark.parametrize("prefix", ["", "a.b", "a*", ">", "a b", "a\tb", "a\n", "\x00"])
def test_a_prefix_that_is_no_token_is_refused(prefix: str) -> None:
    for build in (all_events, open_run):
        with pytest.raises(SubjectError):
            build(prefix)
    with pytest.raises(SubjectError):
        events_of_agent(RUN, AGENT, prefix)


@pytest.mark.parametrize(
    "subject",
    [
        "",
        "axt.server.runs.open",
        f"t1.events.{RUN}.{AGENT}",
        f"axt.events.{RUN}",
        f"axt.events.{RUN}.{AGENT}.more",
        f"axt.events.{RUN}.name",
        f"axt.events.{RUN}.{str(AGENT).upper()}",
    ],
)
def test_a_subject_without_run_and_agent_is_refused(subject: str) -> None:
    with pytest.raises(SubjectError):
        run_and_agent(subject)
