"""The command ``benethos-officina-server``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Coroutine, Sequence

from pydantic import ValidationError

from benethos_officina_server.data.description_files import DescriptionError
from benethos_officina_server.data.messaging.connection import MessagingError
from benethos_officina_server.data.sealing import KeyFileError
from benethos_officina_server.data.storage.address import StorageError
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.domain.users.names import NameRefusedError
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.users import UserRefusedError, Users
from benethos_officina_server.service import serve
from benethos_officina_server.shared.settings import Settings
from benethos_officina_server.web.pages import PagesError


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    parser = argparse.ArgumentParser(
        prog="benethos-officina-server",
        description="The server that receives what the agents report and shows it.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "migrate", help="bring the database to the newest revision of the tables"
    )
    commands.add_parser("serve", help="start the server")
    users = commands.add_parser(
        "users", help="make a user, or let one in again"
    ).add_subparsers(dest="act", required=True)
    for act, meaning in (
        ("create-admin", "make an administrator and print a one-time password"),
        ("set-password", "print a new one-time password for a user"),
        ("reset-second-factor", "take every second factor of a user away"),
    ):
        users.add_parser(act, help=meaning).add_argument("name", metavar="NAME")
    given = parser.parse_args(arguments)

    try:
        settings = Settings()
        if given.command == "migrate":
            upgrade(settings.database_url.get_secret_value())
        elif given.command == "users":
            _run(_about_a_user(settings, given.act, given.name))
        else:
            _serve(settings)
    except ValidationError as error:
        print(_about_settings(error), file=sys.stderr)
        return 2
    except (
        DescriptionError,
        KeyFileError,
        MessagingError,
        NameRefusedError,
        PagesError,
        StorageError,
        UserRefusedError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


def _serve(settings: Settings) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    _run(serve(settings))


async def _about_a_user(settings: Settings, act: str, name: str) -> None:
    """Make a user or let one in again.

    A one-time password is all that goes to the standard output.
    """
    database = Database(settings.database_url.get_secret_value())
    try:
        await database.look_at_tables()
        users = Users(database, Passwords())
        if act == "create-admin":
            made = await users.create_administrator(name)
            done = f"The administrator {made.name} is made."
        elif act == "reset-second-factor":
            gone = await users.reset_second_factor(name)
            print(f"{gone} has no second factor any more.", file=sys.stderr)
            return
        else:
            made = await users.give_one_time_password(name)
            done = f"{made.name} has a new password."
    finally:
        await database.close()
    print(
        f"{done} This one-time password is shown once. It holds for one sign-in, until"
        f" {made.holds_until:%Y-%m-%d %H:%M} UTC:",
        file=sys.stderr,
    )
    print(made.password)


def _run(work: Coroutine[None, None, None]) -> None:
    # The asynchronous side of psycopg does not work with the default loop
    # of Windows.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop) as runner:
        runner.run(work)


def _about_settings(error: ValidationError) -> str:
    """Name each variable that is missing or wrong, without its value."""
    prefix = Settings.model_config.get("env_prefix", "")
    sentences = []
    for problem in error.errors(include_input=False, include_url=False):
        if not problem["loc"]:
            # Two settings do not go together. The text is a sentence of the settings.
            sentences.append(str(problem["ctx"]["error"]))
            continue
        variable = f"{prefix}{problem['loc'][0]}".upper()
        reason = "is not set" if problem["type"] == "missing" else "is not valid"
        sentences.append(f"The variable {variable} {reason}.")
    return " ".join(sentences)
