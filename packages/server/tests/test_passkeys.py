"""A device signs for its user, once, for one address and one question."""

from __future__ import annotations

import json
import logging
import secrets
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.hashes import SHA256
from fido2.cose import ES256
from fido2.utils import websafe_encode
from fido2.webauthn import (
    Aaguid,
    AttestationObject,
    AttestedCredentialData,
    AuthenticatorData,
)
from httpx import ASGITransport, AsyncClient, Response
from starlette.requests import Request

from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.passkeys import (
    Asked,
    PasskeyRefusedError,
    ask_to_make,
    ask_to_sign,
    read_new,
    read_signed,
    takes_passkeys,
)
from benethos_officina_server.domain.users.questions import Questions
from benethos_officina_server.shared.users import Device
from benethos_officina_server.web.asking import answer_of
from benethos_officina_server.web.who_asks import SignIn

pytestmark = pytest.mark.nobody_signed_in
PASSWORD = "a password of my own"
PATH = "/api/me/second-factor"
PAGE = "http://localhost"
FLAG = AuthenticatorData.FLAG


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session", required=True)


def _browser(api: AsyncClient, page: str = PAGE) -> AsyncClient:
    app = api._transport.app  # type: ignore[attr-defined]
    return AsyncClient(
        transport=ASGITransport(app=app), base_url=page, headers={"Origin": page}
    )


async def _enter(browser: AsyncClient, name: str = "Ada") -> dict[str, Any]:
    body = {"name": name, "password": PASSWORD}
    return dict((await browser.post("/api/session", json=body)).json())


async def _new_user(api: AsyncClient, entrance: Entrance, name: str) -> AsyncClient:
    made = await entrance.users.create_administrator(name)
    browser = _browser(api)
    body = {"name": name, "password": made.password}
    await browser.post("/api/session", json=body)
    await browser.put("/api/me/password", json={"new_password": PASSWORD})
    return browser


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> AsyncClient:
    return await _new_user(api, entrance, "Ada")


class Key:
    """A device with one passkey. It answers what a browser hands to the server."""

    def __init__(self) -> None:
        self.id = secrets.token_bytes(16)
        self.counter = 0
        self.flags = FLAG.UP | FLAG.UV
        self.origin = PAGE
        self.place = "localhost"
        self.framed = False
        self._key = ec.generate_private_key(ec.SECP256R1())

    def make(self, options: dict[str, Any]) -> dict[str, Any]:
        public = ES256.from_cryptography_key(self._key.public_key())
        made = AttestedCredentialData.create(Aaguid.NONE, self.id, public)
        data = self._data(self.flags | FLAG.AT, bytes(made))
        attested = AttestationObject.create("none", data, {})
        return self._answer(
            {
                "clientDataJSON": websafe_encode(self._seen("create", options)),
                "attestationObject": websafe_encode(bytes(attested)),
            }
        )

    def sign(self, options: dict[str, Any]) -> dict[str, Any]:
        self.counter += 1
        data, seen = self._data(self.flags), self._seen("get", options)
        signed = self._key.sign(bytes(data) + _hash(seen), ec.ECDSA(SHA256()))
        return self._answer(
            {
                "clientDataJSON": websafe_encode(seen),
                "authenticatorData": websafe_encode(bytes(data)),
                "signature": websafe_encode(signed),
            }
        )

    def _data(self, flags: AuthenticatorData.FLAG, made: bytes = b"") -> Any:
        place = _hash(self.place.encode())
        return AuthenticatorData.create(place, flags, self.counter, made)

    def _seen(self, act: str, options: dict[str, Any]) -> bytes:
        seen = {
            "type": f"webauthn.{act}",
            "challenge": options["challenge"],
            "origin": self.origin,
            "crossOrigin": self.framed,
        }
        return json.dumps(seen).encode()

    def _answer(self, response: dict[str, str]) -> dict[str, Any]:
        name = websafe_encode(self.id)
        return {
            "id": name,
            "rawId": name,
            "type": "public-key",
            "response": response,
            "clientExtensionResults": {},
        }


def _hash(data: bytes) -> bytes:
    return sha256(data).digest()


async def _begin(browser: AsyncClient, **proof: Any) -> dict[str, Any]:
    body = {"proof": {"password": PASSWORD} | proof}
    begun = await browser.post(f"{PATH}/devices/begin", json=body)
    assert begun.status_code == 200, begun.text
    return dict(begun.json())


async def _add(browser: AsyncClient, name: str = "a key", **proof: Any) -> Key:
    key = Key()
    options = await _begin(browser, **proof)
    added = await _send(browser, key.make(options), name)
    assert added.status_code == 201, added.text
    return key


async def _send(browser: AsyncClient, passkey: Any, name: str = "a key") -> Response:
    body = {"name": name, "passkey": passkey}
    return await browser.post(f"{PATH}/devices", json=body)


async def _asked(browser: AsyncClient, path: str = "/api/session/second-factor") -> Any:
    asked = await browser.post(f"{path}/passkey")
    assert asked.status_code == 200, asked.text
    return asked.json()


async def _second(browser: AsyncClient, passkey: Any) -> int:
    body = {"passkey": passkey}
    answer = await browser.post("/api/session/second-factor", json=body)
    return answer.status_code


async def test_a_user_signs_in_with_a_passkey(
    ada: AsyncClient, api: AsyncClient, tables: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    options = await _begin(ada)
    assert options["rp"] == {"name": "Officina", "id": "localhost"}
    assert options["user"]["name"] == "Ada"
    assert options["authenticatorSelection"]["userVerification"] == "required"
    key = Key()
    added = await _send(ada, key.make(options))
    assert (added.status_code, added.headers["cache-control"]) == (201, "no-store")
    assert len(added.json()["codes"]) == 10
    found = (await ada.get(PATH)).json()
    assert [one["name"] for one in found["devices"]] == ["a key"]
    browser = _browser(api)
    begun = await _enter(browser)
    assert begun["ways"] == ["passkey", "recovery_code"]
    asked = await _asked(browser)
    assert [one["id"] for one in asked["allowCredentials"]] == [websafe_encode(key.id)]
    assert asked["userVerification"] == "required"
    assert await _second(browser, key.sign(asked)) == 200
    assert (await browser.get("/api/me")).status_code == 200
    # Neither the challenge nor the passkey stands in a log line.
    for one in (options["challenge"], asked["challenge"], key.id.hex()):
        assert one not in caplog.text


async def test_an_answer_counts_once(ada: AsyncClient, api: AsyncClient) -> None:
    key = await _add(ada)
    browser = _browser(api)
    await _enter(browser)
    first = await _asked(browser)
    answer = key.sign(first)
    assert await _second(browser, answer) == 200
    await _enter(browser)
    # Without a question no answer counts, and an old one does not fit to a new one.
    assert await _second(browser, answer) == 403
    second = await _asked(browser)
    assert await _second(browser, answer) == 403
    # The question was used up by the wrong answer.
    assert await _second(browser, key.sign(second)) == 403
    # The newest question takes the place of the one before.
    old = await _asked(browser)
    await _asked(browser)
    assert await _second(browser, key.sign(old)) == 403
    # Four wrong tries leave one more.
    assert await _second(browser, key.sign(await _asked(browser))) == 200


@pytest.mark.parametrize(
    "changed",
    [
        {"origin": "http://127.0.0.1"},
        {"origin": "https://officina.example"},
        {"origin": "http://localhost:81"},
        {"place": "officina.example"},
        {"flags": FLAG.UP},
        {"flags": FLAG.UV},
        {"framed": True},
        {"counter": -1},
    ],
)
async def test_an_answer_that_does_not_fit_is_refused(
    ada: AsyncClient, api: AsyncClient, changed: dict[str, Any]
) -> None:
    key = await _add(ada)
    browser = _browser(api)
    await _enter(browser)
    assert await _second(browser, key.sign(await _asked(browser))) == 200
    await _enter(browser)
    for name, value in changed.items():
        # A counter that did not grow shows a copy of the key.
        setattr(key, name, value + key.counter if name == "counter" else value)
    assert await _second(browser, key.sign(await _asked(browser))) == 403


async def test_another_key_does_not_sign_for_a_device(
    ada: AsyncClient, api: AsyncClient
) -> None:
    key = await _add(ada)
    browser = _browser(api)
    await _enter(browser)
    other = Key()
    assert await _second(browser, other.sign(await _asked(browser))) == 403
    other.id = key.id
    assert await _second(browser, other.sign(await _asked(browser))) == 403


async def test_a_device_that_does_not_count_is_taken(
    ada: AsyncClient, api: AsyncClient
) -> None:
    key = await _add(ada)
    browser = _browser(api)
    for _ in range(2):
        await _enter(browser)
        key.counter = -1
        assert await _second(browser, key.sign(await _asked(browser))) == 200


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"id": "x"},
        {"id": 1, "rawId": [], "response": None},
        {"id": "eA", "rawId": "eA", "type": "public-key", "response": {}},
        {
            "id": "eA",
            "rawId": "eA",
            "type": "public-key",
            "response": {
                "clientDataJSON": "eA",
                "attestationObject": "eA",
                "authenticatorData": "eA",
                "signature": "eA",
            },
        },
    ],
)
async def test_an_answer_that_is_broken_is_refused(
    ada: AsyncClient, api: AsyncClient, answer: dict[str, Any]
) -> None:
    await _begin(ada)
    refused = await _send(ada, answer)
    assert refused.status_code == 403
    assert "did not answer" in refused.json()["detail"]
    # What was begun is used up.
    assert (await _send(ada, answer)).status_code == 409
    await _add(ada)
    browser = _browser(api)
    await _enter(browser)
    await _asked(browser)
    assert await _second(browser, answer) == 403


def _nested(part: str, value: str) -> dict[str, Any]:
    response = {
        "clientDataJSON": websafe_encode(b"{}"),
        "attestationObject": "eA",
        "authenticatorData": "eA",
        "signature": "eA",
    }
    given = {"id": "eA", "rawId": "eA", "type": "public-key"}
    return given | {"response": response | {part: value}}


@pytest.mark.parametrize(
    "answer",
    [
        _nested("clientDataJSON", websafe_encode(b"[" * 9_000)),
        _nested("attestationObject", websafe_encode(b"\x81" * 9_000)),
        _nested("authenticatorData", websafe_encode(bytes(32) + b"\x85" * 9_000)),
    ],
)
async def test_an_answer_with_lists_in_lists_is_refused(
    ada: AsyncClient, api: AsyncClient, answer: dict[str, Any]
) -> None:
    await _begin(ada)
    assert (await _send(ada, answer)).status_code == 403
    await _add(ada)
    browser = _browser(api)
    await _enter(browser)
    await _asked(browser)
    assert await _second(browser, answer) == 403


async def test_an_answer_that_is_too_long_is_not_read(ada: AsyncClient) -> None:
    await _begin(ada)
    refused = await _send(ada, {"id": "x" * 16_000})
    assert refused.status_code == 422
    assert "xxx" not in refused.text


async def test_a_proof_takes_a_passkey(ada: AsyncClient) -> None:
    key = await _add(ada)

    async def make(**proof: Any) -> int:
        body = {"name": "a trial", "days": 1, "proof": {"password": PASSWORD} | proof}
        return (await ada.post("/api/me/tokens", json=body)).status_code

    assert await make() == 403
    answer = key.sign(await _asked(ada, PATH))
    assert await make(passkey=answer) == 201
    assert await make(passkey=answer) == 403
    # The next device and the end of the first one need a proof too.
    second = await _add(ada, "a phone", passkey=key.sign(await _asked(ada, PATH)))
    devices = (await ada.get(PATH)).json()["devices"]
    assert [one["name"] for one in devices] == ["a key", "a phone"]
    for device, signer in zip(devices, (second, second), strict=True):
        proof = {"password": PASSWORD, "passkey": signer.sign(await _asked(ada, PATH))}
        path = f"{PATH}/devices/{device['id']}"
        gone = await ada.request("DELETE", path, json={"proof": proof})
        assert gone.status_code == 204
    found = (await ada.get(PATH)).json()
    assert (found["devices"], found["recovery_codes_left"]) == ([], 0)


async def test_an_answer_for_one_session_does_not_count_in_another(
    ada: AsyncClient, api: AsyncClient
) -> None:
    key = await _add(ada)
    other = _browser(api)
    await _enter(other)
    assert await _second(other, key.sign(await _asked(other))) == 200
    answer = key.sign(await _asked(ada, PATH))
    await _asked(other, PATH)
    proof = {"password": PASSWORD, "passkey": answer}
    new = {"name": "a trial", "days": 1, "proof": proof}
    assert (await other.post("/api/me/tokens", json=new)).status_code == 403
    assert (await ada.post("/api/me/tokens", json=new)).status_code == 201


async def test_a_passkey_belongs_to_one_address(
    ada: AsyncClient, api: AsyncClient
) -> None:
    await _add(ada)
    # The same server under its number. Browsers make no passkey there.
    browser = _browser(api, "http://127.0.0.1")
    begun = await _enter(browser)
    assert begun["ways"] == ["recovery_code"]
    asked = await browser.post("/api/session/second-factor/passkey")
    assert asked.status_code == 409


def _sent_from(origin: str) -> Request:
    headers = [(b"host", b"agents.example.org"), (b"origin", origin.encode())]
    return Request({"type": "http", "scheme": "https", "path": "/", "headers": headers})


@pytest.mark.parametrize(
    "other",
    [
        "https://agents.example.org:8443",
        "https://x.agents.example.org",
        "http://agents.example.org",
    ],
)
def test_a_passkey_answers_for_the_page_of_the_server_alone(other: str) -> None:
    """The check holds by itself, also for a request that names the other page."""
    key, own = Key(), "https://agents.example.org"
    key.place, key.origin = "agents.example.org", other
    asked = ask_to_make(key.place, uuid4(), "Ada", [])
    with pytest.raises(PasskeyRefusedError):
        read_new(asked, answer_of(_sent_from(other), key.make(asked.options)))
    key.origin = own
    made = read_new(asked, answer_of(_sent_from(own), key.make(asked.options)))
    device = Device(
        id=uuid4(),
        name="a key",
        place=key.place,
        credential_id=made.credential_id,
        credential=made.credential,
        counter=made.counter,
        added_at=datetime.now(UTC),
        used_at=None,
    )
    asked = ask_to_sign(key.place, [device])
    read_signed(asked, [device], answer_of(_sent_from(own), key.sign(asked.options)))
    key.origin = other
    with pytest.raises(PasskeyRefusedError):
        signed = answer_of(_sent_from(other), key.sign(asked.options))
        read_signed(asked, [device], signed)


async def test_no_device_is_asked_at_an_address_in_numbers(
    ada: AsyncClient, api: AsyncClient
) -> None:
    browser = _browser(api, "http://127.0.0.1")
    await _enter(browser)
    body = {"proof": {"password": PASSWORD}}
    refused = await browser.post(f"{PATH}/devices/begin", json=body)
    assert refused.status_code == 409
    assert "localhost" in refused.json()["detail"]
    places = ("127.0.0.1", "[::1]", "::1", "", "localhost", "officina.example")
    assert [takes_passkeys(one) for one in places] == [False] * 4 + [True] * 2


async def test_a_passkey_is_stored_once(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance, tables: str
) -> None:
    key = await _add(ada)
    options = await _begin(ada, passkey=key.sign(await _asked(ada, PATH)))
    # The browser is told which ones the user has, so that the device makes no second.
    excluded = [one["id"] for one in options["excludeCredentials"]]
    assert excluded == [websafe_encode(key.id)]
    again = await _send(ada, key.make(options), "the same key")
    assert (again.status_code, "already" in again.json()["detail"]) == (409, True)
    bo = await _new_user(api, entrance, "Bo")
    other = await _send(bo, key.make(await _begin(bo)))
    assert other.status_code == 409
    with psycopg.connect(tables) as connection:
        rows = connection.execute("SELECT credential_id, place FROM devices").fetchall()
    assert rows == [(key.id, "localhost")]
    # Nobody else removes it.
    device_id = (await ada.get(PATH)).json()["devices"][0]["id"]
    proof = {"proof": {"password": PASSWORD}}
    path = f"{PATH}/devices/{device_id}"
    assert (await bo.request("DELETE", path, json=proof)).status_code == 404


def test_a_question_is_kept_for_five_minutes() -> None:
    now = [0.0]
    questions = Questions(lambda: now[0])
    asks, asked = uuid4(), Asked({}, {})
    questions.keep(asks, asked)
    now[0] = 299.0
    assert questions.take(asks) is asked
    assert questions.take(asks) is None
    questions.keep(asks, asked)
    now[0] = 599.0
    assert questions.take(asks) is None
