"""Put the trial repository into the new Git server and make a token for it.

``setup.sh`` calls this. It writes ``secrets/tests.env`` and prints no password and no
token.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
MAKE = HERE.parent.parent / "trial-repository" / "make.py"
ADDRESS = "http://127.0.0.1:44300"
USER = "trial"
REPOSITORY = "parking"


def main() -> None:
    password = (HERE / "secrets" / "user_password").read_text("utf-8").strip()
    _ask(password, "/user/repos", {"name": REPOSITORY, "private": True})
    of_repository = [{"owner": USER, "name": REPOSITORY}]
    wanted = {
        "name": "tests",
        "scopes": ["write:repository"],
        "repositories": of_repository,
    }
    token = _ask(password, f"/users/{USER}/tokens", wanted)["sha1"]
    _push(token)
    lines = (
        f"GIT_SERVER_ADDRESS={ADDRESS}",
        f"GIT_SERVER_USER={USER}",
        f"GIT_SERVER_PASSWORD={password}",
        f"GIT_SERVER_REPOSITORY={REPOSITORY}",
        f"GIT_SERVER_TOKEN={token}",
    )
    file = HERE / "secrets" / "tests.env"
    file.touch(mode=0o600)
    file.chmod(0o600)
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _credential(secret: str) -> str:
    return "Basic " + base64.b64encode(f"{USER}:{secret}".encode()).decode()


def _ask(password: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{ADDRESS}/api/v1{path}",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "Authorization": _credential(password)},
    )
    with urllib.request.urlopen(request, timeout=30) as answer:
        content: dict[str, Any] = json.load(answer)
    return content


def _push(token: str) -> None:
    """Push the trial repository with the token, which proves that it works."""
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    # Git reads the token from its environment. A command line would show it.
    environment |= {
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.extraHeader",
        "GIT_CONFIG_VALUE_0": f"Authorization: {_credential(token)}",
    }
    with tempfile.TemporaryDirectory() as folder:
        author = ("--name", "Trial", "--address", "trial@example.org")
        made = Path(folder) / REPOSITORY
        subprocess.run([sys.executable, MAKE, made, *author], check=True)
        remote = f"{ADDRESS}/{USER}/{REPOSITORY}.git"
        subprocess.run(
            ["git", "push", "--quiet", remote, "main"],
            cwd=made,
            env=environment,
            check=True,
        )


if __name__ == "__main__":
    main()
