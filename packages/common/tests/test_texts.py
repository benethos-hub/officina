"""Texts are cut at a fixed length and hold nothing that cannot travel."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from agent_xt_common.texts import (
    MAX_NAME,
    MAX_NAMES,
    MAX_TEXT,
    Text,
    cut_name,
    cut_names,
    cut_text,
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
