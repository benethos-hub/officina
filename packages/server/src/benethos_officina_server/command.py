"""The command ``benethos-officina-server``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from benethos_officina_server.data.description_files import DescriptionError
from benethos_officina_server.data.messaging.connection import MessagingError
from benethos_officina_server.data.sealing import KeyFileError
from benethos_officina_server.data.storage.address import StorageError
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.service import serve
from benethos_officina_server.shared.settings import Settings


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
    chosen = parser.parse_args(arguments).command

    try:
        settings = Settings()
        if chosen == "migrate":
            upgrade(settings.database_url.get_secret_value())
        else:
            _serve(settings)
    except ValidationError as error:
        print(_about_settings(error), file=sys.stderr)
        return 2
    except (DescriptionError, KeyFileError, MessagingError, StorageError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


def _serve(settings: Settings) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    # The asynchronous side of psycopg does not work with the default loop
    # of Windows.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(serve(settings), loop_factory=loop)


def _about_settings(error: ValidationError) -> str:
    """Name each variable that is missing or wrong, without its value."""
    prefix = Settings.model_config.get("env_prefix", "")
    sentences = []
    for problem in error.errors(include_input=False, include_url=False):
        variable = f"{prefix}{problem['loc'][0]}".upper()
        reason = "is not set" if problem["type"] == "missing" else "is not valid"
        sentences.append(f"The variable {variable} {reason}.")
    return " ".join(sentences)
