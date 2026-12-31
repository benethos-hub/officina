"""Texts are cut at a fixed length and hold nothing that cannot travel."""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from benethos_officina_common.texts import (
    MAX_NAME,
    MAX_NAMES,
    MAX_TEXT,
    BranchName,
    PlainName,
    Text,
    cut_name,
    cut_names,
    cut_text,
    is_safe_path,
)


def test_a_text_at_the_limit_stays_whole() -> None:
    assert cut_text("a" * MAX_TEXT) == Text(text="a" * MAX_TEXT, cut=False)


def test_a_longer_text_is_cut_and_marked() -> None:
    cut = cut_text("a" * 16_001)
    assert len(cut.text) == 16_000
    assert cut.cut


def test_a_text_past_the_limit_is_refused() -> None:
    with pytest.raises(ValidationError):
        Text(text="a" * (MAX_TEXT + 1), cut=False)


@pytest.mark.parametrize("character", ["\x00", "\ud800", "\udfff"])
def test_a_character_that_cannot_travel_is_replaced(character: str) -> None:
    assert cut_text(f"a{character}b").text == "a\ufffdb"
    assert cut_name(f"a{character}b") == "a\ufffdb"


def test_a_null_character_is_refused() -> None:
    with pytest.raises(ValidationError):
        Text(text="a\x00b", cut=False)


def test_a_long_name_is_cut_and_ends_with_an_ellipsis() -> None:
    assert cut_name("a" * MAX_NAME) == "a" * MAX_NAME
    cut = cut_name("a" * (MAX_NAME + 1))
    assert len(cut) == MAX_NAME
    assert cut.endswith("a\u2026")


def test_a_long_list_of_names_is_cut_and_marked() -> None:
    assert cut_names(["a"] * MAX_NAMES) == (("a",) * MAX_NAMES, False)
    assert cut_names(["a"] * (MAX_NAMES + 1)) == (("a",) * MAX_NAMES, True)


@pytest.mark.parametrize("name", ["a", "parking-fees", "2nd-try", "a" * 60])
def test_a_plain_name_is_taken(name: str) -> None:
    assert TypeAdapter(PlainName).validate_python(name) == name


@pytest.mark.parametrize(
    "name",
    [
        "",
        "A",
        "a b",
        "a_b",
        "..",
        ".",
        "a/b",
        "a\\b",
        "-a",
        "a-",
        "a--b",
        "a\n",
        "a" * 61,
    ],
)
def test_a_name_that_could_be_a_path_or_an_option_is_refused(name: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(PlainName).validate_python(name)


@pytest.mark.parametrize(
    "name", ["main", "release/1.2", "officina/parking-fees_1/a", "A_b", "a" * 250]
)
def test_the_name_of_a_branch_is_taken(name: str) -> None:
    assert TypeAdapter(BranchName).validate_python(name) == name


@pytest.mark.parametrize(
    "name",
    ["", "-x", "a..b", "a//b", "/a", "a/", "a.", "a.lock", "a/.b", "a b", "a:b", "a\n"],
)
def test_a_name_that_git_does_not_take_for_a_branch_is_refused(name: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(BranchName).validate_python(name)


@pytest.mark.parametrize(
    "path",
    ["a", "a/b.txt", "..a/b..c", ".github/x", "git~10/x", "a.git/x", "a b", "ab:c"],
)
def test_a_path_below_the_folder_is_safe(path: str) -> None:
    assert is_safe_path(path)


@pytest.mark.parametrize(
    "path",
    ["", "/a", "a/", "a//b", ".", "../a", "a/.. /b", "C:a", "a\\b", "a\nb", "a\x7f"]
    + [".git", "a/.GIT/x", ".git. /x", "git~1/x", ".git::$INDEX_ALLOCATION/x", "a/:b"],
)
def test_a_path_that_leads_elsewhere_or_into_git_is_not_safe(path: str) -> None:
    assert not is_safe_path(path)
