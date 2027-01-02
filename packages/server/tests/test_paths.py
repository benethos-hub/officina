"""Each path of the server names the right that it needs."""

from __future__ import annotations

from fastapi.routing import APIRoute, APIWebSocketRoute
from starlette.routing import Route

from benethos_officina_server.domain.rights import Right
from benethos_officina_server.web.app import without_parts
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.who_may import THINGS

AT_A_PLACE = {Right.READ, Right.OPERATE, Right.OWN}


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


def test_a_right_at_a_place_goes_with_the_one_id_that_leads_there() -> None:
    for path, needs in PATHS.items():
        ids = [name for name in THINGS if f"{{{name}}}" in path]
        assert len(ids) == (needs.right in AT_A_PLACE), path


def test_reading_is_enough_for_what_changes_nothing_and_for_nothing_else() -> None:
    # Who reads a project may have its repository packed for the download.
    pack = "POST /api/projects/{project_id}/repository-pack"
    for path, needs in PATHS.items():
        if needs.right in AT_A_PLACE:
            reads = path.startswith(("GET ", "LIVE ")) or path == pack
            assert (needs.right == Right.READ) == reads, path


def test_the_sign_in_alone_needs_nothing() -> None:
    for path, needs in PATHS.items():
        of_the_sign_in = path.split()[1].startswith("/api/session")
        assert (needs.right == Right.NOTHING) == of_the_sign_in, path
