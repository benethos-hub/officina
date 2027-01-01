"""The command ``benethos-officina-worker``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
from collections.abc import Callable, Sequence
from functools import cache, partial
from pathlib import Path

from pydantic import ValidationError
from pydantic_ai.models import Model
from pydantic_settings import SettingsError

from benethos_officina_worker.connection.opening import connect
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.folders import sweep
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.files.disk import Disk
from benethos_officina_worker.models import (
    ModelNameError,
    marked,
    model_for,
    searcher_for,
)
from benethos_officina_worker.shared.containers import ContainerError, Containers
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.shared.networks import remove_old_networks
from benethos_officina_worker.shared.settings import Settings
from benethos_officina_worker.turns.worker import Worker

BuildModel = Callable[[str, Settings], Model]

# Pydantic AI asks an address of its maker once a day whether a newer version
# exists, and says so in a banner. The presence of a variable turns each off.
_TURNED_OFF = ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER")
_SIGNALS = [signal.SIGINT, signal.SIGTERM]
if sys.platform == "win32":
    _SIGNALS.append(signal.SIGBREAK)

# Commands see what is below the folder for the copies.
_APART = (
    ("copies", "repositories"),
    ("files", "repositories"),
    ("files", "copies"),
    ("folders", "repositories"),
    ("folders", "copies"),
    ("folders", "files"),
)

_log = logging.getLogger(__name__)


def main(
    arguments: Sequence[str] | None = None, build_model: BuildModel = model_for
) -> int:
    """Run the command and return its exit code."""
    for variable in _TURNED_OFF:
        os.environ.setdefault(variable, "1")
    parser = argparse.ArgumentParser(
        prog="benethos-officina-worker",
        description="Run agents for the server of Officina.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    work = commands.add_parser(
        "work", help="take tasks from the server until a signal arrives"
    )
    work.add_argument(
        "--repositories",
        type=_folder,
        help="the folder that holds the repositories of the projects, each under the"
        " name that its project gives",
    )
    work.add_argument(
        "--copies",
        type=_folder,
        help="the folder for the copies that agents of a project read and that"
        " agents change files in",
    )
    work.add_argument(
        "--files",
        type=_folder,
        help="the folder for the files of the projects whose files lie on a disk. Every"
        " worker needs the same one",
    )
    work.add_argument(
        "--folders",
        type=_folder,
        help="the folder that holds the folders which projects name. Agents read them"
        " and change nothing there",
    )
    chosen = parser.parse_args(arguments)
    if chosen.repositories is not None and chosen.copies is None:
        # The agents of a project read a copy too.
        parser.error("--repositories needs --copies")
    for one, other in _APART:
        folders = (getattr(chosen, one), getattr(chosen, other))
        if None not in folders and _overlap(*folders):
            parser.error(f"--{one} and --{other} must not lie in one another")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    # It writes a line for each request to a model, with the address.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    try:
        settings = Settings()
        repositories = Repositories(chosen.repositories)
        worker_for = partial(
            Worker,
            disk=None if chosen.files is None else Disk(chosen.files),
            folders=chosen.folders,
        )
        asyncio.run(
            _work(settings, repositories, chosen.copies, worker_for, build_model)
        )
    except ValidationError as error:
        return _refuse(_about_settings(error), 2)
    except SettingsError:
        # The mapping of the models is the one setting that is read as JSON.
        return _refuse("The variable OFFICINA_WORKER_MODELS is not valid.", 2)
    except ServerConnectionError as error:
        return _refuse(str(error), 1)
    return 0


def containers_for(settings: Settings) -> Containers | None:
    """Return what runs commands, or ``None``. The log says which of them it is."""
    if settings.sandbox_image is None:
        _log.info("The worker runs no commands. It has no image for them.")
        return None
    containers = Containers(settings.sandbox_image)
    try:
        containers.look()
    except ContainerError as error:
        _log.warning("The worker runs no commands. %s", error)
        return None
    remove_old_networks()
    _log.info("Commands run in sandboxes from the image %s.", settings.sandbox_image)
    return containers


def look_for_searcher(settings: Settings) -> Model | None:
    """Return the model that searches the web, or ``None``. The log says which."""
    try:
        searcher = searcher_for(settings)
    except ModelNameError as error:
        _log.warning("The worker does not search the web. %s", error)
        return None
    if searcher is None:
        _log.info("The worker does not search the web. No model is set for it.")
    else:
        _log.info("The model %s searches the web.", settings.search_model)
    return searcher


async def _work(
    settings: Settings,
    repositories: Repositories,
    copies: Path | None,
    worker_for: Callable[..., Worker],
    build_model: BuildModel,
) -> None:
    @cache
    def model(name: str) -> Model:
        return build_model(name, settings)

    def marked_model(name: str, marks: Marks) -> Model:
        return marked(model(name), marks)

    if copies is not None:
        # A folder of repositories is named together with one for the workplaces only.
        for clear in (partial(sweep, copies), repositories.sweep):
            try:
                await asyncio.to_thread(clear)
            except OSError as error:
                _log.warning("Old folders stay. %s", type(error).__name__)
    async with connect(
        settings.nats_address,
        settings.nats_user,
        settings.nats_password.get_secret_value(),
        settings.subject_prefix,
    ) as connection:
        places = Copies(repositories, copies, containers_for(settings))
        searcher = look_for_searcher(settings)
        _log.info("The worker waits for tasks.")
        worker = worker_for(
            connection,
            marked_model,
            places,
            None if searcher is None else partial(marked, searcher),
            sign_interval=settings.sign_interval,
            repeat_within=settings.repeat_within,
            models=tuple(settings.models),
        )
        await worker.run(_stop_on_a_signal())
        _log.info("The worker has stopped.")


def _stop_on_a_signal() -> asyncio.Event:
    """Return an event that the first signal to end sets."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    def handle(number: int, frame: object) -> None:
        loop.call_soon_threadsafe(stop.set)

    # The loop of Windows takes no handlers of its own.
    for number in _SIGNALS:
        signal.signal(number, handle)
    return stop


def _refuse(sentence: str, code: int) -> int:
    print(sentence, file=sys.stderr)
    return code


def _folder(path: str) -> Path:
    folder = Path(path)
    if not folder.is_dir():
        raise argparse.ArgumentTypeError(f"there is no folder {path}")
    # A tool that opens files refuses a link, also this one.
    return folder.resolve()


def _overlap(one: Path, other: Path) -> bool:
    one, other = one.resolve(), other.resolve()
    return one.is_relative_to(other) or other.is_relative_to(one)


def _about_settings(error: ValidationError) -> str:
    """Name each variable that is missing or wrong, without its value."""
    prefix = Settings.model_config.get("env_prefix", "")
    sentences = []
    for problem in error.errors(include_input=False, include_url=False):
        variable = f"{prefix}{problem['loc'][0]}".upper()
        reason = "is not set" if problem["type"] == "missing" else "is not valid"
        if len(problem["loc"]) > 1:
            reason = "is not valid"  # A part of the value is missing.
        sentences.append(f"The variable {variable} {reason}.")
    return " ".join(dict.fromkeys(sentences))
