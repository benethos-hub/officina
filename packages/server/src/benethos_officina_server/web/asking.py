"""What the requests about users share: who asks, and how a refusal is answered."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request

from benethos_officina_common.users import Proof, SecondFactor
from benethos_officina_server.domain.rights import Act, NotAllowedError, may
from benethos_officina_server.domain.users.brakes import TooManyTriesError
from benethos_officina_server.domain.users.factors import Second
from benethos_officina_server.domain.users.names import NameRefusedError
from benethos_officina_server.domain.users.passkeys import Answer
from benethos_officina_server.domain.users.proofs import Given, ProofRefusedError
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.web.origin import own_origin
from benethos_officina_server.web.who_asks import address_of

NOBODY: dict[int | str, dict[str, Any]] = {401: {"description": "Nobody is signed in"}}
TOO_MANY: dict[int | str, dict[str, Any]] = {
    429: {"description": "Too many wrong tries. `Retry-After` holds the seconds."}
}
WITH_A_PROOF: dict[int | str, dict[str, Any]] = (
    NOBODY | TOO_MANY | {403: {"description": "The proof does not hold"}}
)
NOT_AN_ADMINISTRATOR: dict[int | str, dict[str, Any]] = {
    403: {"description": "Only an administrator does this"}
}
NO_PASSKEY = "You have no passkey for this address."
_NOT_ALLOWED = "Only an administrator does this."


def _anybody(request: Request) -> SignedIn | None:
    found: SignedIn | None = request.state.signed_in
    return found


def _somebody(found: Annotated[SignedIn | None, Depends(_anybody)]) -> SignedIn:
    if found is None:
        raise HTTPException(401, "Nobody is signed in.")
    return found


def _user_id(found: Annotated[SignedIn | None, Depends(_anybody)]) -> UUID | None:
    return None if found is None else found.user.id


# Who asks, or ``None``. Then the id of that user, for what keeps who did something.
# Then who asks, or a refusal.
Anybody = Annotated[SignedIn | None, Depends(_anybody)]
By = Annotated[UUID | None, Depends(_user_id)]
Somebody = Annotated[SignedIn, Depends(_somebody)]


def _who_may(act: Act) -> Callable[[SignedIn], SignedIn]:
    def check(asks: Somebody) -> SignedIn:
        if not may(asks.user, act):
            raise HTTPException(403, _NOT_ALLOWED)
        return asks

    return check


# Who asks and may do it, or a refusal.
Managing = Annotated[SignedIn, Depends(_who_may(Act.MANAGE_USERS))]
ReadingAll = Annotated[SignedIn, Depends(_who_may(Act.READ_EVERY_SIGN_IN))]


def refuse_other_users(found: Anybody) -> None:
    """Refuse the settings for all projects to one who is no administrator.

    Nobody is signed in on a server that asks for no sign-in. Everyone changes them
    there.
    """
    if found is not None and not may(found.user, Act.CHANGE_SETTINGS_FOR_ALL):
        raise HTTPException(403, _NOT_ALLOWED)


def given_with(request: Request, proof: Proof | None) -> Given:
    """Return what a request brings to show who it is."""
    if proof is None:
        return Given(address_of(request))
    password = proof.password.get_secret_value()
    asks: SignedIn | None = request.state.signed_in
    return Given(
        address_of(request),
        password,
        second_in(request, proof),
        None if asks is None else asks.session_id,
    )


def second_in(request: Request, sent: SecondFactor) -> Second:
    """Return the second factor that a request holds, if any."""
    code, recovery_code = sent.code, sent.recovery_code
    return Second(
        code=None if code is None else code.get_secret_value(),
        recovery_code=(
            None if recovery_code is None else recovery_code.get_secret_value()
        ),
        passkey=None if sent.passkey is None else answer_of(request, sent.passkey),
    )


def answer_of(request: Request, passkey: dict[str, Any]) -> Answer:
    """Return what a device answered, with the page that it has to name.

    That is the page of this server, and not the one that the request says it is from.
    """
    return Answer(place_of(request), own_origin(request), passkey)


def place_of(request: Request) -> str:
    """Return the name of this server in the address of the page."""
    return request.url.hostname or ""


@contextmanager
def refuse_what_does_not_hold() -> Iterator[None]:
    """Answer a proof, a name or an act that is refused."""
    try:
        yield
    except ProofRefusedError as error:
        parts = "password or the second factor" if error.with_a_factor else "password"
        raise HTTPException(403, f"The {parts} is wrong.") from None
    except NotAllowedError:
        raise HTTPException(403, _NOT_ALLOWED) from None
    except NameRefusedError as error:
        raise HTTPException(422, str(error)) from None
    except TooManyTriesError as error:
        after = {"Retry-After": str(error.seconds)}
        raise HTTPException(429, str(error), after) from None
