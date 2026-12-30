"""An answer to an agent arrives, however long it is."""

from __future__ import annotations

from agent_xt_common.texts import MAX_TEXT
from agent_xt_server.domain.texts import CUT, done


def test_an_answer_that_is_too_long_is_cut() -> None:
    assert done("a" * MAX_TEXT).text == "a" * MAX_TEXT
    long = done("a" * (MAX_TEXT + 1)).text
    assert (len(long), long.endswith(CUT)) == (MAX_TEXT, True)
