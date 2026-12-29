"""The command ``agent-xt-agents``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path

from pydantic import ValidationError
from pydantic_ai.models import Model
from pydantic_settings import SettingsError

from agent_xt_agents.agent import RunnableAgent, build_agent
from agent_xt_agents.connection import ServerConnectionError, connect
from agent_xt_agents.models import model_for
from agent_xt_agents.settings import Settings
from agent_xt_agents.turn import BuildAgent
from agent_xt_agents.worker import Worker
from agent_xt_common.turns import Briefing

BuildModel = Callable[[str, Settings], Model]

# Pydantic AI asks an address of its maker once a day whether a newer version
# exists, and says so in a banner. The presence of a variable turns each off.
_TURNED_OFF = ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER")
_SIGNALS = [signal.SIGINT, signal.SIGTERM]
if sys.platform == "win32":
    _SIGNALS.append(signal.SIGBREAK)

_log = logging.getLogger(__name__)


def main(
    arguments: Sequence[str] | None = None, build_model: BuildModel = model_for
) -> int:
    """Run the command and return its exit code."""
    for variable in _TURNED_OFF:
        os.environ.setdefault(variable, "1")
    parser = argparse.ArgumentParser(
        prog="agent-xt-agents", description="Run agents for the server of agent-xt."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    work = commands.add_parser(
        "work", help="take tasks from the server until a signal arrives"
    )
    work.add_argument(
        "--workdir",
        required=True,
        type=_folder,
        help="the working directory, whose files the agents can read",
    )
    chosen = parser.parse_args(arguments)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    # It writes a line for each request to a model, with the address.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    try:
        settings = Settings()
        asyncio.run(_work(settings, chosen.workdir, build_model))
    except ValidationError as error:
        return _refuse(_about_settings(error), 2)
    except SettingsError:
        # The mapping of the models is the one setting that is read as JSON.
        return _refuse("The variable AGENT_XT_WORKER_MODELS is not valid.", 2)
    except ServerConnectionError as error:
        return _refuse(str(error), 1)
    return 0


def agent_builder(settings: Settings, build_model: BuildModel) -> BuildAgent:
    """Return what builds an agent with the models that its type names."""

    @cache
    def model(name: str) -> Model:
        return build_model(name, settings)

    def build(briefing: Briefing) -> RunnableAgent:
        kind = briefing.type
        adviser = None if kind.adviser is None else model(kind.adviser)
        return build_agent(briefing, model(kind.model), adviser)

    return build


async def _work(settings: Settings, directory: Path, build_model: BuildModel) -> None:
    async with connect(
        settings.nats_address,
        settings.nats_user,
        settings.nats_password.get_secret_value(),
        settings.subject_prefix,
    ) as connection:
        _log.info("The worker waits for tasks.")
        build = agent_builder(settings, build_model)
        await Worker(connection, build, directory).run(_stop_on_a_signal())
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
    return folder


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
