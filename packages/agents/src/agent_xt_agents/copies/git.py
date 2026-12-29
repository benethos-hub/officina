"""Run Git on the machine of the worker."""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

# The most seconds that one call may take. A large repository takes a while.
_TIME_LIMIT = 600
# What Git needs of the environment of the worker. The rest holds its
# credentials.
_PASSED_ON = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
_SETTINGS = {
    # The settings of the person who started the worker do not count. They could
    # sign a commit or run a program.
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "LC_ALL": "C",
}
_ALWAYS = (
    # No hook runs, and no program that watches the files.
    *("-c", "core.hooksPath=/dev/null"),
    *("-c", "core.fsmonitor=false"),
    # Nothing goes on in the background after the call.
    *("-c", "gc.auto=0"),
    *("-c", "maintenance.auto=false"),
)

_log = logging.getLogger(__name__)


class GitError(Exception):
    """A call of Git failed. The reason stands in the log of the worker."""


def git(folder: Path, *arguments: str) -> str:
    """Run Git in a folder and return its output, or raise ``GitError``."""
    environment = {
        name: value for name in _PASSED_ON if (value := os.environ.get(name))
    }
    try:
        done = subprocess.run(
            ["git", *_ALWAYS, *arguments],
            cwd=folder,
            env=environment | _SETTINGS,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIME_LIMIT,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        _log.warning("Git failed with %s: %s", error.returncode, error.stderr.strip())
        raise GitError(arguments[0]) from None
    except (OSError, subprocess.TimeoutExpired) as error:
        _log.warning("Git did not run: %s", type(error).__name__)
        raise GitError(arguments[0]) from None
    return done.stdout.strip()
