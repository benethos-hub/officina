"""No test of the agents reaches a model."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pydantic_ai.models import override_allow_model_requests


@pytest.fixture(autouse=True)
def no_model_requests() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield
