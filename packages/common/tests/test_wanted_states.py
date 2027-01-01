"""A person names a state of a repository by a branch, a tag or a commit."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from benethos_officina_common import projects
from benethos_officina_common.messages import from_bytes, to_bytes
from benethos_officina_common.messaging.packs import (
    MAX_STATES,
    NamedState,
    StatesToChoose,
    TellStates,
    WantedState,
)
from benethos_officina_common.texts import MAX_BRANCH

# NATS carries messages of up to 1 MiB.
MOST = 1_048_576


@pytest.mark.parametrize("kind", [WantedState, projects.WantedState])
@pytest.mark.parametrize(
    ("fields", "fits"),
    [
        ({"kind": "branch", "name": "team/next"}, True),
        ({"kind": "tag", "name": "v1.0"}, True),
        ({"kind": "commit", "name": "0123abc"}, True),
        ({"kind": "commit", "name": "a" * 40}, True),
        ({"kind": "commit", "name": "0123ab"}, False),
        ({"kind": "commit", "name": "HEAD~12"}, False),
        ({"kind": "commit", "name": "0123abc\n"}, False),
        ({"kind": "tag", "name": ""}, False),
    ],
)
def test_a_name_has_to_fit_its_kind(
    kind: Any, fields: dict[str, Any], fits: bool
) -> None:
    if fits:
        assert kind(**fields).name == fields["name"]
    else:
        with pytest.raises(ValidationError):
            kind(**fields)


def test_the_longest_list_fits_into_a_message() -> None:
    # Each of these characters takes four bytes.
    named = NamedState(name="\U0001f697" * MAX_BRANCH, commit="a" * 64)
    every = (named,) * MAX_STATES
    states = StatesToChoose(branches=every, more_branches=1, tags=every, more_tags=2)
    told = TellStates(pack=uuid4(), attempt=1, states=states)
    sent = to_bytes(told)
    assert len(sent) < MOST / 2
    assert from_bytes(TellStates, sent) == told
