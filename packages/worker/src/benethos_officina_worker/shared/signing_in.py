"""The credential for one remote, in the form that Git takes."""

from __future__ import annotations

from base64 import b64encode, urlsafe_b64encode
from collections.abc import Iterator
from urllib.parse import quote

from benethos_officina_common.messaging.credentials import Credential

# So many signs of a credential in a row are struck, and not the whole one alone. A
# text can be cut in the middle of it.
_PIECE = 12
_INSTEAD = "[credential]"
# The bytes that are space when a file is read with one sign for each byte.
_SPACES = bytes(one for one in range(256) if chr(one).isspace())


class SignIn:
    """Signs Git in at one address and at no other.

    Git gets the credential as a header in a setting. Neither the address nor the line
    of a command holds it. No text of this object shows it.
    """

    def __init__(self, address: str, credential: Credential) -> None:
        self._address = address
        secret = credential.secret.get_secret_value()
        pair = f"{credential.user}:{secret}"
        self._encoded = b64encode(pair.encode()).decode()
        self._pieces = {
            piece for one in (secret, self._encoded) for piece in _pieces_of(one)
        }
        self._sizes = {len(piece) for piece in self._pieces}
        # The same pieces as a file can hold them.
        self._in_files = {piece.encode() for piece in self._pieces} | {
            piece.encode("latin-1") for piece in self._pieces if max(piece) <= "\xff"
        }

    @property
    def settings(self) -> dict[str, str]:
        """The settings of Git by their names. The value is a secret."""
        name = f"http.{self._address}.extraHeader"
        return {name: f"Authorization: Basic {self._encoded}"}

    @property
    def file(self) -> bytes:
        """The same as a file of settings. It is a secret."""
        lines = (
            f'[http "{self._address}"]',
            f"\textraHeader = Authorization: Basic {self._encoded}",
            # The header goes to no other address.
            "\tfollowRedirects = false",
        )
        return "\n".join([*lines, ""]).encode()

    def holds(self, content: bytes) -> bool:
        """Say whether a file holds the credential or a longer piece of it.

        It finds what ``strike`` finds in a text. A large file takes little memory,
        and the worker can do it in a thread.
        """
        bare = content.translate(None, _SPACES)
        return any(
            bare[begin : begin + size] in self._in_files
            for size in {len(piece) for piece in self._in_files}
            for begin in range(len(bare) - size + 1)
        )

    def strike(self, text: str) -> str:
        """Return a text without the credential and without a longer piece of it.

        This finds the forms in which Git and the usual programs show it, also when
        space stands in between. A command that wants to hide it finds another form.
        """
        places = [place for place, sign in enumerate(text) if not sign.isspace()]
        bare = "".join(text[place] for place in places)
        found = sorted(
            (begin, begin + size)
            for size in self._sizes
            for begin in range(len(bare) - size + 1)
            if bare[begin : begin + size] in self._pieces
        )
        kept, done = [], 0
        for begin, end in found:
            first, after = places[begin], places[end - 1] + 1
            if first >= done:
                kept += [text[done:first], _INSTEAD]
            done = max(done, after)
        return "".join([*kept, text[done:]])


def _pieces_of(secret: str) -> Iterator[str]:
    """Return the pieces of every form in which a secret can be shown."""
    data = secret.encode()
    forms = [secret, quote(secret, safe=""), data.hex(), data.hex().upper()]
    for before in range(3):
        # What stands before it moves the signs of base64. Those at both ends belong
        # to its neighbours in part.
        whole = bytes(before) + data
        first, last = -(-before * 8 // 6), len(whole) * 8 // 6
        forms += [
            encode(whole).decode()[first:last]
            for encode in (b64encode, urlsafe_b64encode)
        ]
    for form in forms:
        size = min(_PIECE, len(form))
        for begin in range(len(form) - size + 1):
            yield form[begin : begin + size]
