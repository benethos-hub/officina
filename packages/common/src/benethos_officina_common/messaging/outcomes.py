"""How an agent ends a run that has to do with the confirmed result of a thread.

The server enters such a run by itself and acts on what stands here. The words of the
agent stand beside it, in the result of the run.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from benethos_officina_common.messages import Message
from benethos_officina_common.messaging.requests_to_merge import Requested

# How an agent is to end a run that the server entered. One that writes a directory
# hands it over with a request and leaves no outcome.
Ends = Literal["joining", "check", "directory", "request_to_merge"]
# How the tests ended. "not_run" says that there are some and that they could not run,
# "none" that the project has none.
Tests = Literal["passed", "failed", "not_run", "none"]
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


Outcome = Annotated[Joined | Checked | Requested, Field(discriminator="kind")]
