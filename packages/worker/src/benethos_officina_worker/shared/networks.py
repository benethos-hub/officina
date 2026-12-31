"""Make the network of a sandbox and remove it.

Each sandbox with a network has one of its own, so that it reaches no other container.
"""

from __future__ import annotations

import logging
import subprocess
import time

from benethos_officina_worker.shared.runtime import ContainerError, docker, failed

_LABEL = "officina=sandbox"
# A network with room for 13 containers. Docker takes it out of its own ranges.
_SMALL = ("--subnet", "0.0.0.0/28")
_ATTEMPTS = 20

_log = logging.getLogger(__name__)


def make_network(name: str) -> None:
    """Make a network, unless there is one with this name.

    Raise ``ContainerError`` when Docker has no range of addresses left.
    """
    # The system allows 15 characters. Rules of a firewall can name all by the first.
    bridge = f"offs-{name.removeprefix('officina-')[:10]}"
    named = ("--opt", f"com.docker.network.bridge.name={bridge}", name)
    words = ("network", "create", "--label", _LABEL)
    made = docker(*words, *_SMALL, *named)
    if not _is_there(made):
        # Docker before 29.0 does not know the short form for a range.
        made = docker(*words, *named)
    if not _is_there(made):
        raise failed("No network could be made", made)


def _is_there(made: subprocess.CompletedProcess[str]) -> bool:
    return made.returncode == 0 or "already exists" in made.stderr


def remove_network(name: str) -> None:
    """Remove a network. One that is not there does no harm.

    Docker can need a moment after the last container has gone.
    """
    for _ in range(_ATTEMPTS):
        done = docker("network", "rm", name)
        if done.returncode == 0 or "not found" in done.stderr:
            return
        time.sleep(0.1)
    _log.warning("The network %s is left over. %s", name, done.stderr.strip())


def remove_old_networks() -> None:
    """Remove the networks that lost workers left behind.

    One that a container uses stays. A sandbox whose container has gone gets a new one
    with its next command.
    """
    filters = ("--filter", f"label={_LABEL}", "--filter", "until=1h")
    try:
        done = docker("network", "prune", "--force", *filters)
    except ContainerError as error:
        _log.warning("Old networks stay. %s", error)
        return
    if done.returncode:
        _log.warning("Old networks stay. %s", done.stderr.strip())
