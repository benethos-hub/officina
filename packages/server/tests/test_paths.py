"""Each path of the server names the right that it needs."""

from __future__ import annotations

from fastapi.routing import APIRoute, APIWebSocketRoute
from starlette.routing import Route

from benethos_officina_server.web.app import without_parts
from benethos_officina_server.web.paths import PATHS


def _paths() -> set[str]:
    """Return what the application answers, as the list names it."""
    found = set()
    for route in without_parts().routes:
        if isinstance(route, APIWebSocketRoute):
            found.add(f"LIVE {route.path}")
            continue
        assert isinstance(route, APIRoute | Route)
        # The server answers ``HEAD`` wherever it answers ``GET``.
        methods = (route.methods or set()) - {"HEAD"}
        assert methods, route.path
        found |= {f"{method} {route.path}" for method in methods}
    return found


def test_every_path_names_the_right_that_it_needs() -> None:
    assert set(PATHS) == _paths(), "enter the path in web/paths.py"
