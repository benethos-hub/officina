"""The mirrors of a download page, each with its host and its newest version."""

from __future__ import annotations

from collections.abc import Iterable

import attr
import idna
from packaging.version import Version


@attr.s(frozen=True)
class Mirror:
    """A place that offers a copy of the downloads."""

    host: str = attr.ib()
    version: Version = attr.ib(converter=Version)

    @property
    def address(self) -> str:
        """Return the address of the mirror, also for a host with special letters."""
        return f"https://{idna.encode(self.host).decode('ascii')}/"


def newest(mirrors: Iterable[Mirror]) -> Mirror:
    """Return the mirror with the newest version. A trial version counts less."""
    return max(mirrors, key=lambda one: (not one.version.is_prerelease, one.version))
