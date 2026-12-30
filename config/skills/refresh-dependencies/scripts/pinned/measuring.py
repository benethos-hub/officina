"""Find everything that a repository pins, and ask what there is that is newer."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from pinned import actions, images, languages, node_packages, vulnerabilities
from pinned.asking import Asking, NoAnswerError
from pinned.fitting import Fit, Fitting
from pinned.pins import Newer, Pin
from pinned.python_index import PythonIndex, Release
from pinned.python_projects import Limit, Project, python_projects
from pinned.python_versions import Version
from pinned.repository import Files
from pinned.vulnerabilities import NODE, PYTHON, Package, Vulnerability

# Lock files and lists of other tools. Nobody shall believe that they were looked at.
_NOT_READ: Final = (
    r"poetry\.lock|pdm\.lock|pipfile(\.lock)?|pylock(\..+)?\.toml|conda-lock\.yml"
    r"|environment\.ya?ml|setup\.py|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|deno\.lock"
    r"|cargo\.lock|go\.mod|gemfile\.lock|composer\.lock|mix\.lock|packages\.lock\.json"
    r"|.+\.csproj|gradle\.lockfile|build\.gradle(\.kts)?|pom\.xml|package\.resolved"
    r"|pubspec\.lock|flake\.lock|\.terraform\.lock\.hcl"
)
_OF_POETRY: Final = re.compile(r"^\[tool\.poetry\..*dependencies\]", re.MULTILINE)
OF_VULNERABILITIES: Final = "known vulnerabilities"


@dataclass(frozen=True)
class MeasuredProject:
    """A project with what can become of each of its packages."""

    project: Project
    # The version of Python for which that was worked out.
    python: Version
    fits: dict[str, Fit]


@dataclass(frozen=True)
class Loose:
    """A limit of a package without a pinned version, and a newer one past it."""

    limit: Limit
    newest: Release
    # In how many other places the same limit stands.
    more: int


@dataclass
class Measured:
    """What was found out about a repository."""

    now: datetime
    projects: list[MeasuredProject] = field(default_factory=list)
    loose: list[Loose] = field(default_factory=list)
    vulnerable: dict[Package, list[Vulnerability]] = field(default_factory=dict)
    pins: dict[Pin, Newer] = field(default_factory=dict)
    # What nobody was asked for or what has no answer, by the reason.
    unknown: dict[str, list[str]] = field(default_factory=dict)

    def note(self, why: str, what: str) -> None:
        those = self.unknown.setdefault(why, [])
        if what not in those:
            those.append(what)


def measured(files: Files, asking: Asking, now: datetime, running: Version) -> Measured:
    """Return what a repository pins and what there is for it.

    ``running`` is the Python of this machine. It counts where a project allows it.
    """
    found = Measured(now)
    index = PythonIndex(asking)
    for project in python_projects(files, now):
        fitting = Fitting(project, index, running)
        fits = fitting.fits()
        found.projects.append(MeasuredProject(project, fitting.python, fits))
        for one in project.pinned.values():
            if why := one.closed or index.missing.get(one.name, ""):
                found.note(why, f"{one.name} {one.version}")
    _ask_for_loose(found, index)
    nodes = node_packages.locked(files)
    for node in nodes:
        if node.closed:
            found.note(node.closed, f"{node.name} {node.version}")
    _ask_for_vulnerable(found, asking, nodes)
    _ask_for_pins(found, asking, files)
    for name in files.like(_NOT_READ):
        found.note("this program does not read such a file", name)
    for name in files.like(r"pyproject\.toml"):
        if _OF_POETRY.search(files.text(name)):
            found.note("this program does not read what Poetry writes there", name)
    return found


def _ask_for_loose(found: Measured, index: PythonIndex) -> None:
    """Look at the limits of packages that have no pinned version."""
    limits: dict[tuple[str, str], list[Limit]] = {}
    for project in (one.project for one in found.projects):
        # What a lock file does not hold is a part of the project itself.
        others = [] if project.is_locked else project.limits
        for one in (*project.to_build, *others):
            if one.name in project.pinned and one not in project.to_build:
                continue
            if why := project.closed.get(one.name):
                found.note(why, one.name)
            elif one.requirement.range is None:
                found.note(
                    "it comes from an address, or its limit is unreadable", one.name
                )
            elif one.allowed:
                limits.setdefault((one.name, one.allowed), []).append(one)
    index.load(name for name, _ in limits)
    for (name, _), those in limits.items():
        if name in index.missing:
            found.note(index.missing[name], name)
        allowed, newest = those[0].requirement.range, _newest(index, name)
        if allowed and newest and not allowed.allows(newest.version):
            found.loose.append(Loose(those[0], newest, len(those) - 1))


def _newest(index: PythonIndex, name: str) -> Release | None:
    """Return the newest version of a package that is meant for all."""
    there = [one for one in index.releases(name) if not one.withdrawn]
    final = [one for one in there if not one.version.is_early]
    return final[-1] if final else None


def _ask_for_vulnerable(
    found: Measured, asking: Asking, nodes: Iterable[node_packages.LockedNode]
) -> None:
    those = [
        Package(PYTHON, one.name, str(version))
        for project in found.projects
        for one in project.project.pinned.values()
        for version in one.versions
        if not one.closed
    ]
    those += [Package(NODE, one.name, one.version) for one in nodes if not one.closed]
    found.vulnerable, why = vulnerabilities.ask(asking, those)
    if why:
        found.note(why, f"a part of the {OF_VULNERABILITIES}")


def _ask_for_pins(found: Measured, asking: Asking, files: Files) -> None:
    """Ask for everything that can only be listed here."""
    now, answers = found.now, dict[Pin, Newer | NoAnswerError]()
    of_images = images.find(files)
    answers |= images.ask(asking, of_images)
    of_actions = actions.find(files)
    answers |= actions.ask(asking, of_actions, now)
    of_languages = languages.find(files)
    answers |= languages.ask(asking, of_languages, now.date())
    of_node = node_packages.find(files)
    answers |= node_packages.ask(asking, of_node, now)
    for pin in (*of_images, *of_actions, *of_languages, *of_node):
        answer = answers.get(pin)
        if isinstance(answer, Newer):
            found.pins[pin] = answer
        else:
            found.note(pin.closed or str(answer), f"{pin.title} ({pin.where})")
