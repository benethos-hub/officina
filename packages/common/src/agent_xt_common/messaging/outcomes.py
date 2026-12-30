"""How an agent ends a run that brings a result together with the start of a project.

The server enters such a run by itself and acts on what stands here. The words of the
agent stand beside it, in the result of the run.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from agent_xt_common.messages import Message

# Which of the two an agent is to give.
Ends = Literal["joining", "check"]
# How the tests ended. "none" says that no test was run.
Tests = Literal["passed", "failed", "none"]
Verdict = Literal["yes", "no", "unsure"]


class Joined(Message):
    """An agent brought the start and a result together, or gave up."""

    kind: Literal["joining"] = "joining"
    # Whether its last commit holds the start.
    start_is_in: bool
    tests: Tests


class Checked(Message):
    """A second agent read what the first one did."""

    kind: Literal["check"] = "check"
    verdict: Verdict


Outcome = Annotated[Joined | Checked, Field(discriminator="kind")]
