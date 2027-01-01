"""The message of a failed test shows no secret of a test server."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
TESTS = """
def test_by_the_values_of_fixtures(nats_values, nats_worker, nats_server):
    raise AssertionError

def test_by_a_comparison(nats_worker):
    assert nats_worker[1] == "another"

def test_by_a_text(nats_worker):
    assert nats_worker[1] not in f"before {nats_worker[1]} after"

def test_by_an_output(nats_server):
    print(f"signed in with {nats_server[1]}")

def test_by_a_server_that_is_not_there(empty_postgres_url):
    pass
"""


def test_a_failed_test_shows_no_secret(tmp_path: Path) -> None:
    # Made for this test. No server knows them.
    worker, server, database = uuid4().hex, uuid4().hex, f"{uuid4().hex}@:/"
    (tmp_path / "nats").write_text(
        "NATS_ADDRESS=nats://127.0.0.1:1\n"
        f"NATS_WORKER_USER=worker\nNATS_WORKER_PASSWORD={worker}\n"
        f"NATS_SERVER_USER=server\nNATS_SERVER_PASSWORD={server}\n"
    )
    (tmp_path / "postgres").write_text(
        "POSTGRES_HOST=127.0.0.1\nPOSTGRES_PORT=1\n"
        f"POSTGRES_USER=tests\nPOSTGRES_PASSWORD={database}\n"
    )
    shutil.copy(ROOT / "conftest.py", tmp_path)
    (tmp_path / "test_any.py").write_text(TESTS)
    variables = {
        **os.environ,
        "OFFICINA_NATS_TESTS": str(tmp_path / "nats"),
        "OFFICINA_POSTGRES_TESTS": str(tmp_path / "postgres"),
        "PGCONNECT_TIMEOUT": "2",
    }

    # With the local values of each frame and the output of the tests that pass.
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-l", "-rA", "-p", "no:cacheprovider", "."],
        cwd=tmp_path,
        env=variables,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    said = done.stdout + done.stderr
    assert "3 failed, 1 passed, 1 error" in said
    assert "signed in with <hidden>" in said
    for secret in (worker, server, database.split("@")[0]):
        # A part of one would tell as much.
        assert secret[:8] not in said
        assert secret[-8:] not in said
