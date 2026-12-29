"""The credential for one remote, in the form that Git takes."""

from __future__ import annotations

from base64 import b64encode

from agent_xt_common.messaging.credentials import Credential


class SignIn:
    """Signs Git in at one address and at no other.

    Git gets the credential as a header in a setting. Neither the address nor the line
    of a command holds it. No text of this object shows it.
    """

    def __init__(self, address: str, credential: Credential) -> None:
        self._address = address
        pair = f"{credential.user}:{credential.secret.get_secret_value()}"
        self._encoded = b64encode(pair.encode()).decode()

    @property
    def settings(self) -> dict[str, str]:
        """The settings of Git by their names. The value is a secret."""
        name = f"http.{self._address}.extraHeader"
        return {name: f"Authorization: Basic {self._encoded}"}
