"""Which containers a round of tests takes to be left over."""

from __future__ import annotations

from pathlib import Path

from leftover_sandboxes import folder_of_the_rounds, left_over

RUNNING, DEAD = 100, 200


def _round(rounds: Path, name: str, lock: str | None) -> str:
    """Make the folder of a round. Return a folder that a container mounts in it."""
    folder = rounds / name
    folder.mkdir()
    if lock is not None:
        (folder / ".lock").write_text(lock)
    return str(folder / "test_any" / "copy")


def test_only_the_sandboxes_of_rounds_that_have_ended_are_left_over(
    tmp_path: Path,
) -> None:
    rounds = tmp_path.resolve() / "pytest-of-someone"
    rounds.mkdir()
    containers = [
        ("of-a-running-round", [_round(rounds, "pytest-1", str(RUNNING))]),
        ("of-a-killed-round", [_round(rounds, "pytest-2", str(DEAD))]),
        ("of-a-killed-round-network", [str(rounds / "pytest-2" / "copy")]),
        ("of-a-round-that-ended", [_round(rounds, "pytest-3", None)]),
        # The file of a round holds no number while it is being written.
        ("of-a-round-that-begins", [_round(rounds, "pytest-4", "")]),
        ("of-a-removed-folder", [str(rounds / "pytest-0" / "copy")]),
        ("of-a-system", [str(tmp_path / "officina" / "copies" / "one")]),
        ("of-no-folder", []),
    ]

    found = left_over(containers, rounds, lambda number: number == RUNNING)

    assert found == {
        "of-a-killed-round",
        "of-a-round-that-ended",
        "of-a-removed-folder",
    }


def test_the_rounds_are_found_from_the_folder_of_one(tmp_path: Path) -> None:
    rounds = tmp_path.resolve() / "pytest-of-someone"

    assert folder_of_the_rounds(rounds / "pytest-7") == rounds
    # Where a round runs in several processes, each has a folder of its own in it.
    assert folder_of_the_rounds(rounds / "pytest-7" / "popen-gw0") == rounds
    assert folder_of_the_rounds(Path(tmp_path.anchor) / "named") is None
