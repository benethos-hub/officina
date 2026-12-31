"""The requests for the second factor of the own user."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response

from benethos_officina_common import users as sent
from benethos_officina_server.domain.users.factors import NoPasskeyError
from benethos_officina_server.domain.users.own_factors import (
    FactorRefusedError,
    FactorsOfUsers,
    UnknownFactorError,
    WrongCodeError,
)
from benethos_officina_server.domain.users.passkeys import PasskeyRefusedError
from benethos_officina_server.shared.users import CodeApp, Device
from benethos_officina_server.web.asking import (
    NO_PASSKEY,
    NOBODY,
    WITH_A_PROOF,
    Somebody,
    answer_of,
    given_with,
    place_of,
    refuse_what_does_not_hold,
)
from benethos_officina_server.web.who_asks import address_of

_PATH = "/api/me/second-factor"
_REFUSED: dict[int | str, dict[str, Any]] = {
    409: {"description": "It cannot be added. The answer says why."}
}


def add_factor_routes(app: FastAPI, factors: FactorsOfUsers) -> None:
    @app.get(_PATH, responses=NOBODY)
    async def read_second_factor(asks: Somebody) -> sent.OwnSecondFactor:
        """Read what the own user has as a second factor."""
        found = await factors.read(asks.user.id)
        return sent.OwnSecondFactor(
            devices=[_sent(one) for one in found.devices],
            apps=[_sent(one) for one in found.apps],
            recovery_codes_left=found.codes_left,
            possible=found.possible,
        )

    @app.post(_PATH + "/passkey", responses=NOBODY | _REFUSED)
    async def ask_device_for_proof(request: Request, asks: Somebody) -> dict[str, Any]:
        """Return what the browser asks a device whose answer goes into a `proof`.

        The answer counts once and within five minutes. A new question takes the place
        of the one before.
        """
        with _refuse():
            return await factors.ask_for_proof(asks, place_of(request))

    @app.post(_PATH + "/recovery-codes", responses=WITH_A_PROOF | _REFUSED)
    async def make_recovery_codes(
        proof: sent.ProofOfAsker, request: Request, response: Response, asks: Somebody
    ) -> sent.RecoveryCodes:
        """Make recovery codes in place of the old ones. No later answer holds them."""
        with _refuse():
            given = given_with(request, proof.proof)
            codes = await factors.make_recovery_codes(asks, given)
        response.headers["Cache-Control"] = "no-store"
        return sent.RecoveryCodes(codes=codes)

    _add_device_routes(app, factors)
    _add_app_routes(app, factors)


def _add_device_routes(app: FastAPI, factors: FactorsOfUsers) -> None:
    @app.post(_PATH + "/devices/begin", responses=WITH_A_PROOF | _REFUSED)
    async def begin_device(
        proof: sent.ProofOfAsker, request: Request, asks: Somebody
    ) -> dict[str, Any]:
        """Return what the browser asks a device to make a passkey.

        Browsers make one under a name with HTTPS or under `localhost`. The device is
        stored with its answer, within five minutes.
        """
        with _refuse():
            given = given_with(request, proof.proof)
            return await factors.begin_device(asks, given, place_of(request))

    @app.post(
        _PATH + "/devices",
        status_code=201,
        responses=NOBODY
        | _REFUSED
        | {403: {"description": "The device did not answer as it was asked"}},
    )
    async def add_device(
        new: sent.NewDevice, request: Request, response: Response, asks: Somebody
    ) -> sent.RecoveryCodes:
        """Add the device that was asked. The other sessions of the user end.

        With the first second factor come recovery codes. No later answer holds them.
        """
        with _refuse():
            codes = await factors.add_device(
                asks, new.name, answer_of(request, new.passkey), address_of(request)
            )
        response.headers["Cache-Control"] = "no-store"
        return sent.RecoveryCodes(codes=codes)

    @app.delete(
        _PATH + "/devices/{device_id}",
        status_code=204,
        responses=WITH_A_PROOF | {404: {"description": "Unknown device"}},
    )
    async def remove_device(
        device_id: UUID, proof: sent.ProofOfAsker, request: Request, asks: Somebody
    ) -> None:
        """Remove a device. The other sessions of the user end.

        The recovery codes go with the last second factor.
        """
        with _refuse():
            given = given_with(request, proof.proof)
            await factors.remove_device(asks, device_id, given)


def _add_app_routes(app: FastAPI, factors: FactorsOfUsers) -> None:
    @app.post(_PATH + "/apps/begin", responses=WITH_A_PROOF | _REFUSED)
    async def begin_app(
        proof: sent.ProofOfAsker, request: Request, response: Response, asks: Somebody
    ) -> sent.NewApp:
        """Begin to add an app that shows codes. No later answer holds its secret.

        The app is stored with its first code, within 15 minutes.
        """
        with _refuse():
            made = await factors.begin_app(asks, given_with(request, proof.proof))
        response.headers["Cache-Control"] = "no-store"
        return sent.NewApp(secret=made.secret, picture=made.picture)

    @app.post(
        _PATH + "/apps",
        status_code=201,
        responses=NOBODY | _REFUSED | {403: {"description": "The code is wrong"}},
    )
    async def add_app(
        first: sent.FirstCode, request: Request, response: Response, asks: Somebody
    ) -> sent.RecoveryCodes:
        """Add the app that was begun. The other sessions of the user end.

        With the first second factor come recovery codes. No later answer holds them.
        """
        with _refuse():
            codes = await factors.add_app(
                asks, first.name, first.code.get_secret_value(), address_of(request)
            )
        response.headers["Cache-Control"] = "no-store"
        return sent.RecoveryCodes(codes=codes)

    @app.delete(
        _PATH + "/apps/{app_id}",
        status_code=204,
        responses=WITH_A_PROOF | {404: {"description": "Unknown app"}},
    )
    async def remove_app(
        app_id: UUID, proof: sent.ProofOfAsker, request: Request, asks: Somebody
    ) -> None:
        """Remove an app. The other sessions of the user end.

        The recovery codes go with the last second factor.
        """
        with _refuse():
            await factors.remove_app(asks, app_id, given_with(request, proof.proof))


@contextmanager
def _refuse() -> Iterator[None]:
    try:
        with refuse_what_does_not_hold():
            yield
    except FactorRefusedError as error:
        raise HTTPException(409, str(error)) from None
    except WrongCodeError:
        raise HTTPException(403, "The code is wrong.") from None
    except PasskeyRefusedError:
        text = "The device did not answer as it was asked. Try again."
        raise HTTPException(403, text) from None
    except NoPasskeyError:
        raise HTTPException(409, NO_PASSKEY) from None
    except UnknownFactorError:
        raise HTTPException(404, "There is no second factor with this id.") from None


def _sent(one: CodeApp | Device) -> sent.Factor:
    return sent.Factor(
        id=one.id, name=one.name, added=one.added_at, last_used=one.used_at
    )
