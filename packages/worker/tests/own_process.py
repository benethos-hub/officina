"""Start a worker of a test in a process of its own, so that it can be killed."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

_HERE: Final = str(Path(__file__).resolve().parent)


def begin_process(
    script: str, *arguments: str, **settings: Any
) -> subprocess.Popen[Any]:
    """Run a script with the variables of the test. Its errors go into a pipe.

    It finds the modules that the tests of the worker share.
    """
    before = os.environ.get("PYTHONPATH")
    path = os.pathsep.join([_HERE, before] if before else [_HERE])
    return subprocess.Popen(
        [sys.executable, "-c", script, *arguments],
        stderr=subprocess.PIPE,
        env=os.environ | {"PYTHONPATH": path},
        **settings,
    )
