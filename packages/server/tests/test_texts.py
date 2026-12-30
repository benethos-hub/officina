"""An answer to an agent arrives, however long it is."""

from __future__ import annotations

from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_server.domain.texts import CUT, done


def test_an_answer_that_is_too_long_is_cut() -> None:
    assert done("a" * MAX_TEXT).text == "a" * MAX_TEXT
    long = done("a" * (MAX_TEXT + 1)).text
    assert (len(long), long.endswith(CUT)) == (MAX_TEXT, True)
