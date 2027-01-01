"""A worker that starts removes what others left half made or half removed."""

from __future__ import annotations

import os
import time
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_worker.copies import folders
from benethos_officina_worker.copies.folders import sweep
from benethos_officina_worker.copies.repositories import Repositories

HOUR = 60 * 60


def _make(folder: Path, name: str, hours: int) -> Path:
    place = folder / name
    place.mkdir(parents=True)
    (place / "a.txt").write_text("words")
    changed = time.time() - hours * HOUR
    os.utime(place, (changed, changed))
    return place


@pytest.mark.parametrize(
    "name",
    [
        *("{id}.{end}", "{id}.reading.{end}", "sources/a/.{end}"),
        *("{id}.removed", "{id}.reading.removed"),
    ],
)
def test_what_is_left_goes_after_a_day(name: str, tmp_path: Path) -> None:
    old, young = [
        _make(tmp_path, name.format(id=uuid4(), end=uuid4().hex), hours)
        for hours in (25, 23)
    ]
    sweep(tmp_path)
    assert (old.exists(), young.exists()) == (False, True)


@pytest.mark.parametrize(
    "name",
    ["{id}", "{id}.closing", "{id}.reading", "sources/a/17", "other", "other.removed"],
)
def test_every_other_folder_stays(name: str, tmp_path: Path) -> None:
    place = _make(tmp_path, name.format(id=uuid4()), 100)
    sweep(tmp_path)
    assert place.exists()


def test_a_repository_that_is_half_made_goes_after_a_day(tmp_path: Path) -> None:
    old, young = [
        _make(tmp_path, f".parking.site.{uuid4().hex}", hours) for hours in (25, 23)
    ]
    # A repository of a project, and folders that a person can have put there.
    others = [
        _make(tmp_path, name, 100)
        for name in ("parking", f"parking.{uuid4().hex}", ".cache", ".git")
    ]
    Repositories(tmp_path).sweep()
    assert (old.exists(), young.exists()) == (False, True)
    assert all(one.exists() for one in others)
    # A worker without a folder of repositories has nothing to look at.
    Repositories().sweep()


def test_a_folder_that_cannot_be_removed_does_not_keep_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    for _ in range(2):
        _make(tmp_path, f"{uuid4()}.{uuid4().hex}", 25)
    asked = []

    def fails(folder: Path) -> None:
        asked.append(folder)
        raise PermissionError

    monkeypatch.setattr(folders, "remove_folder", fails)
    sweep(tmp_path)
    assert len(asked) == 2
    assert caplog.text.count("is left over. PermissionError") == 2
