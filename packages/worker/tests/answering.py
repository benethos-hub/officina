"""Let a small web server of the tests answer beside the test."""

from __future__ import annotations

from http.server import ThreadingHTTPServer
from threading import Thread

# How often the server looks whether it should stop. Python's default is half a
# second, and each test that uses such a server would wait that long at its end.
_LOOKS_EVERY = 0.01


def answer_beside(server: ThreadingHTTPServer) -> None:
    """Answer in a thread of its own until somebody calls ``shutdown``."""
    Thread(target=server.serve_forever, args=(_LOOKS_EVERY,), daemon=True).start()
