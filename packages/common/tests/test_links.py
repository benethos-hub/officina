"""Tests for what counts as a link."""

from __future__ import annotations

import sys
from pathlib import Path

from benethos_officina_common.links import is_link


def _link(link: Path, folder: Path) -> None:
    """Make a link to a folder. Windows allows a junction to every user."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(folder), str(link))
    else:
        link.symlink_to(folder, target_is_directory=True)


def test_what_is_no_link(tmp_path: Path) -> None:
    (tmp_path / "file").touch()
    assert not is_link(tmp_path)
    assert not is_link(tmp_path / "file")
    assert not is_link(tmp_path / "missing")


def test_a_link_is_one_also_when_it_leads_nowhere(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    _link(tmp_path / "link", folder)
    assert is_link(tmp_path / "link")
    folder.rmdir()
    assert is_link(tmp_path / "link")
