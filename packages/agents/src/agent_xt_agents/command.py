"""The command ``agent-xt-agents``."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError
from pydantic_ai.models import Model
from pydantic_settings import SettingsError

from agent_xt_agents.agent import build_agent
from agent_xt_agents.models import ModelNameError, model_for
from agent_xt_agents.reporting import ReportFailedError, run_and_report
from agent_xt_agents.settings import Settings
from agent_xt_client.connection import ServerConnectionError, connect
from agent_xt_common.events import AgentFailed
from agent_xt_common.texts import MAX_TEXT

BuildModel = Callable[[str, Settings], Model]

# Pydantic AI asks an address of its maker once a day whether a newer version
# exists, and says so in a banner. The presence of a variable turns each off.
_TURNED_OFF = ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER")


def main(
    arguments: Sequence[str] | None = None, build_model: BuildModel = model_for
) -> int:
    """Run the command and return its exit code."""
    for variable in _TURNED_OFF:
        os.environ.setdefault(variable, "1")
    parser = argparse.ArgumentParser(
        prog="agent-xt-agents", description="Start an agent that reports to the server."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run one agent on a task")
    run.add_argument("--task", required=True, type=_task, help="what the agent does")
    run.add_argument(
        "--workdir",
        required=True,
        type=_folder,
        help="the working directory, whose files the agent can read",
    )
    run.add_argument("--model", required=True, help="the logical name of the model")
    chosen = parser.parse_args(arguments)

    try:
        settings = Settings()
        model = build_model(chosen.model, settings)
        return asyncio.run(
            _run(settings, model, chosen.task, chosen.workdir, chosen.model)
        )
    except ValidationError as error:
        return _refuse(_about_settings(error), 2)
    except SettingsError:
        # The mapping of the models is the one setting that is read as JSON.
        return _refuse("The variable AGENT_XT_WORKER_MODELS is not valid.", 2)
    except ModelNameError as error:
        return _refuse(str(error), 2)
    except (ServerConnectionError, ReportFailedError) as error:
        return _refuse(str(error), 1)


async def _run(
    settings: Settings, model: Model, task: str, directory: Path, name: str
) -> int:
    async with connect(
        settings.nats_address,
        settings.nats_user,
        settings.nats_password.get_secret_value(),
        settings.subject_prefix,
    ) as server:
        run_id = await server.open_run(task)
        print(run_id, flush=True)
        last = await run_and_report(
            build_agent(model),
            task,
            directory,
            run_id=run_id,
            model=name,
            report=server.report,
        )
    if isinstance(last, AgentFailed):
        return _refuse(f"The agent failed with {last.data.error}.", 1)
    return 0


def _refuse(sentence: str, code: int) -> int:
    print(sentence, file=sys.stderr)
    return code


def _task(text: str) -> str:
    if not text.strip():
        raise argparse.ArgumentTypeError("the task is empty")
    if len(text) > MAX_TEXT:
        raise argparse.ArgumentTypeError(
            f"the task is longer than {MAX_TEXT} characters"
        )
    return text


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
