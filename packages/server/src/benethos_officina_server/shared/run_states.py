"""The states of a run in which something still happens."""

from __future__ import annotations

from benethos_officina_common.states import RunState

# The run has begun, or begins as soon as a worker takes its task.
AT_WORK = (RunState.OPENED, RunState.RUNNING)
# With those that wait for their place in the line.
UNFINISHED = (RunState.WAITING, *AT_WORK)
