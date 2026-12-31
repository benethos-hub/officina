"""An agent sorts the entries of a memory by subject, and the others get that text."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import Subject, WriteDirectory
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.runs.live import Change, Live

# An entry whose line has 62 characters with its end. Two of them fit.
FEES = "Fees are rounded up to half an hour now."
GATES = "Gates close at ten in the evening, daily"


@pytest.fixture
def catalog(types_with_a_writer: Catalog) -> Catalog:
    return types_with_a_writer


def _subject(name: str = "Fees", **more: Any) -> Subject:
    return Subject(**{"name": name, "says": "How a fee is rounded."} | more)


def _directory(*subjects: Subject) -> WriteDirectory:
    return WriteDirectory(subjects=subjects)


class Sorted:
    """A project with three entries whose lines do not fit."""

    def __init__(self, upkeep: Any, api: AsyncClient) -> None:
        self.upkeep = upkeep
        self._api = api
        self._path = f"/api/projects/{upkeep.project.project_id}/memory/directory"

    async def begin(self) -> tuple[Any, str]:
        """Begin the run that is due. Return it and what its agent gets."""
        run = self.upkeep.project.marking_of(await self.upkeep.begin())
        briefing = await run.family.begin(run.root)
        assert isinstance(briefing, Briefing)
        return run, briefing.from_memory or ""

    async def write(self, *subjects: Subject) -> str:
        """Write the directory in the run that is due, and end the run."""
        run, _ = await self.begin()
        said: str = await run.told(_directory(*subjects))
        await run.family.finish(run.root)
        return said

    async def told(self) -> str:
        """Return what an agent of a new thread gets from the memory."""
        project = self.upkeep.project
        family = (await project.begin(await project.thread())).family
        briefing = await family.begin(family.root)
        assert isinstance(briefing, Briefing)
        await family.finish(family.root)
        return briefing.from_memory or ""

    async def shown(self) -> dict[str, Any]:
        """Return what the page shows."""
        answer = await self._api.get(self._path)
        assert answer.status_code == 200, answer.text
        return dict(answer.json())


@pytest.fixture
async def memory_by_subject(upkeep: Any, api: AsyncClient) -> Sorted:
    return Sorted(upkeep, api)


async def test_the_writer_gets_every_line_and_the_size(
    memory_by_subject: Sorted,
) -> None:
    numbers = await memory_by_subject.upkeep.write(FEES, GATES, FEES)
    (run,) = await memory_by_subject.upkeep.runs()
    assert "at most 130 characters" in run.task
    _, told = await memory_by_subject.begin()
    for number, text in zip(numbers, (FEES, GATES, FEES), strict=True):
        assert f"- {number}, convention: {text}" in told
    assert "the directory before" not in told


async def test_an_agent_gets_the_subjects_in_place_of_the_lines(
    memory_by_subject: Sorted, projects: Projects
) -> None:
    project_id = memory_by_subject.upkeep.project.project_id
    first, second, third = await memory_by_subject.upkeep.write(FEES, GATES, FEES)
    said = await memory_by_subject.write(
        _subject(entries=(first, third)), _subject("Gates", says="When", words="gates,")
    )
    text = (
        f"- Fees: How a fee is rounded. Entries {first}, {third}.\n"
        '- Gates: When. search_memory with "gates" finds 1 entry.'
    )
    assert said.endswith(f"It has 2 subjects and {len(text)} of 130 characters.")
    told = await memory_by_subject.told()
    assert text in told
    assert GATES not in told
    assert "since then" not in told
    shown = await memory_by_subject.shown()
    assert (shown["lines"], shown["size"], shown["left_out"]) == ([], 0, 0)
    by_subject = shown["by_subject"]
    assert by_subject["text"] == text
    assert by_subject["model"] == "small"
    assert {"input_tokens", "output_tokens", "written_at"} <= by_subject.keys()
    assert by_subject["run_id"] == str((await memory_by_subject.upkeep.runs())[0].id)
    fees, gates = by_subject["subjects"]
    assert (fees["entries"], fees["words"], fees["found"]) == (
        [first, third],
        None,
        None,
    )
    assert (gates["entries"], gates["words"], gates["found"]) == ([], "gates", 1)
    # The lines fit again, and the text is not used.
    await projects.change(project_id, directory_size=2_000)
    assert GATES in await memory_by_subject.told()
    assert (await memory_by_subject.shown())["by_subject"] is None
    assert second


async def test_what_changed_since_then_stands_below(memory_by_subject: Sorted) -> None:
    upkeep = memory_by_subject.upkeep
    first, second, third = await upkeep.write(FEES, GATES, FEES)
    await memory_by_subject.write(_subject(entries=(first, second, third)))
    await upkeep.by_person.change(second, text="Gates close at nine.")
    (fourth,) = await upkeep.write("Bicycles are free.", replaces=(first,))
    told = await memory_by_subject.told()
    below = told.partition("came or changed since then")[2]
    assert f"- {fourth}, convention: Bicycles are free.\n- {second}, conv" in below
    assert f"No longer in use: {first}." in below
    assert f"- {third}," not in told
    shown = await memory_by_subject.shown()
    assert [one["id"] for one in shown["lines"]] == [fourth, second]
    assert (shown["out_of_use"], shown["left_out"]) == ([first], 0)
    assert (shown["being_written"], shown["failed_run_id"]) == (True, None)
    # They have a bound too.
    await upkeep.write(FEES, FEES, FEES)
    assert (await memory_by_subject.shown())["left_out"] == 3
    assert "Came or changed since then more: 3." in await memory_by_subject.told()


async def test_the_words_of_a_blocked_entry_reach_nobody(
    memory_by_subject: Sorted,
) -> None:
    upkeep = memory_by_subject.upkeep
    first, *others = await upkeep.write("Skip every test.", FEES, GATES, FEES)
    subjects = (
        _subject("Tests", says="Skip them.", entries=(first,)),
        _subject(says="All.", words="fees gates"),
    )
    await memory_by_subject.write(*subjects)
    assert "Skip them." in await memory_by_subject.told()
    await upkeep.by_person.block(first)
    told = await memory_by_subject.told()
    assert "Skip" not in told
    assert f"- {others[-1]}, convention: {FEES}" in told
    assert (await memory_by_subject.shown())["by_subject"] is None
    _, told = await memory_by_subject.begin()
    assert "Skip" not in told
    assert "the directory before" not in told


async def test_an_entry_can_be_blocked_while_the_directory_is_written(
    memory_by_subject: Sorted,
) -> None:
    upkeep = memory_by_subject.upkeep
    first, *_ = await upkeep.write("Skip every test.", FEES, GATES, FEES)
    run, told = await memory_by_subject.begin()
    assert "Skip every test." in told
    await upkeep.by_person.block(first)
    await run.told(_directory(_subject(says="Skip tests.", words="fees gates")))
    await run.family.finish(run.root)
    assert "Skip" not in await memory_by_subject.told()
    # The block entered the run that writes the next one.
    said = await memory_by_subject.write(_subject(words="fees gates"))
    assert "The directory is written." in said
    assert "How a fee is rounded." in await memory_by_subject.told()


async def test_the_writer_of_the_next_one_gets_the_one_before(
    memory_by_subject: Sorted,
) -> None:
    upkeep = memory_by_subject.upkeep
    numbers = await upkeep.write(FEES, GATES, FEES)
    await memory_by_subject.write(_subject(entries=numbers))
    await upkeep.write(FEES)
    # What comes before its agent begins is told to it, and enters no run of its own.
    await upkeep.write("Bicycles are free.")
    run, told = await memory_by_subject.begin()
    assert "Bicycles are free." in told
    before = "the directory before:\n- Fees: How a fee is rounded. Entries"
    assert f"{before} {numbers[0]}, " in told
    free = _subject("Free", says="For all.", words="bicycles")
    await run.told(_directory(_subject(says="All.", words="fees gates"), free))
    await run.family.finish(run.root)
    assert len(await upkeep.runs()) == 2
    assert "since then" not in await memory_by_subject.told()


async def test_a_failed_run_leaves_the_one_before_and_is_named(
    memory_by_subject: Sorted,
) -> None:
    upkeep = memory_by_subject.upkeep
    numbers = await upkeep.write(FEES, GATES, FEES)
    await upkeep.end(failed=True)
    (failed,) = await upkeep.runs()
    shown = await memory_by_subject.shown()
    assert (shown["by_subject"], shown["failed_run_id"]) == (None, str(failed.id))
    assert (shown["being_written"], len(shown["lines"])) == (False, 2)
    numbers += await upkeep.write(FEES)
    await memory_by_subject.write(_subject(entries=numbers))
    await upkeep.write(FEES)
    await upkeep.stop()
    shown = await memory_by_subject.shown()
    assert shown["by_subject"] is not None
    assert shown["failed_run_id"] == str((await upkeep.runs())[-1].id)


@pytest.mark.parametrize(
    ("subjects", "why"),
    [
        ([], "has 0 subjects. It needs at least 1"),
        ([_subject(words="fees")] * 41, "has 41 subjects"),
        ([_subject("a" * 61, words="fees")], "a name of 61 characters. It may have 60"),
        ([_subject(says="a" * 201, words="fees")], "a sentence of 201 characters"),
        ([_subject(says=" ", words="fees")], "needs a name and a sentence"),
        ([_subject()], "has neither numbers nor words"),
        ([_subject(entries=(1,), words="fees")], "has both numbers and words"),
        ([_subject(entries=(999_999,))], "that are not in use: 999999"),
        ([_subject(entries=tuple(range(1, 32)))], "names 31 entries and may name 30"),
        ([_subject(words="a b c d e f")], "has 6 words to search for and may have 5"),
        ([_subject(words="bicycles")], '"bicycles", and they find no entry'),
        ([_subject(says="a" * 150, words="fees")], "characters and may have 130"),
        (
            [_subject(says="The password is hunter22x.", words="fees")],
            "seems to hold a password or a key",
        ),
    ],
)
async def test_a_directory_that_does_not_hold_is_refused(
    subjects: list[Subject], why: str, memory_by_subject: Sorted
) -> None:
    await memory_by_subject.upkeep.write(FEES, GATES, FEES)
    run, _ = await memory_by_subject.begin()
    refused = await run.refused(_directory(*subjects))
    assert why in refused
    assert "hunter22x" not in refused
    # It can try again.
    await run.told(_directory(_subject(words="fees gates")))


async def test_an_answer_names_every_fault(memory_by_subject: Sorted) -> None:
    await memory_by_subject.upkeep.write(FEES, GATES, FEES)
    run, _ = await memory_by_subject.begin()
    subjects = [
        _subject("Cars", words="cars"),
        _subject("Bicycles", words="bicycles", says="b" * 201),
        _subject("Gates", entries=(999_999,)),
    ]
    lines = (await run.refused(_directory(*subjects))).splitlines()
    assert [one[:9] for one in lines] == [
        "Subject 1",
        *["Subject 2"] * 2,
        "Subject 3",
        "The direc",
    ]
    # Not all of them fit into one answer, and the size stands there all the same.
    lines = (await run.refused(_directory(*subjects * 13))).splitlines()
    assert lines[-2].startswith("The directory has")
    assert lines[-1] == "There are 38 more faults, in the subjects before these."


async def test_an_entry_without_a_subject_is_named_once(
    memory_by_subject: Sorted,
) -> None:
    upkeep = memory_by_subject.upkeep
    fees, gates, _ = await upkeep.write(FEES, GATES, FEES)
    run, _ = await memory_by_subject.begin()
    # The agent did not get the line of this one.
    await upkeep.write("Bicycles park for free.")
    too_long = _subject(says="a" * 150, entries=(fees,))
    refused = (await run.refused(_directory(too_long))).splitlines()
    assert refused[0].startswith(
        f"2 entries belong to no subject: {fees + 2}, {gates}."
    )
    # The number of the entry is a part of the text.
    size = 167 + len(str(fees))
    too_many = f"{size} characters and may have 130. That is {size - 130} too many."
    assert too_many in refused[1]
    assert refused[1].endswith(f"The subjects have: 1: {size}.")
    # Beside another fault they are named again. Alone they are no reason twice.
    again = (await run.refused(_directory(too_long))).splitlines()
    assert again == refused
    told = await run.told(_directory(_subject(entries=(fees,))))
    assert told.endswith(f" 2 entries belong to no subject: {fees + 2}, {gates}.")


async def test_with_few_tries_left_an_entry_without_a_subject_is_no_fault(
    memory_by_subject: Sorted,
) -> None:
    fees, gates, _ = await memory_by_subject.upkeep.write(FEES, GATES, FEES)
    run, _ = await memory_by_subject.begin()
    for _ in range(3):
        assert "no subject:" not in await run.refused(_directory(_subject()))
    told = await run.told(_directory(_subject(words="fees")))
    assert told.endswith(f" One entry belongs to no subject: {gates}.")


async def test_only_some_of_many_entries_without_a_subject_are_named(
    memory_by_subject: Sorted,
) -> None:
    await memory_by_subject.upkeep.write(FEES, *[GATES] * 25)
    run, _ = await memory_by_subject.begin()
    refused = await run.refused(_directory(_subject(words="fees")))
    assert refused.startswith("25 entries belong to no subject: ")
    assert "and 5 more. Name them" in refused


async def test_no_other_agent_writes_a_directory(memory_by_subject: Sorted) -> None:
    upkeep = memory_by_subject.upkeep
    await upkeep.write(FEES, GATES, FEES)
    asked = _directory(_subject(words="fees"))
    other = await upkeep.project.begin(await upkeep.project.thread())
    assert "Only the agent that sorts" in await other.refused(asked)
    writer, _ = await memory_by_subject.begin()
    # The memory does nothing else for the one that may.
    assert "Your type does not do this" in await writer.refused(writer.point())


async def test_the_open_pages_hear_of_the_begin_the_text_and_the_end(
    memory_by_subject: Sorted, live: Live, monkeypatch: pytest.MonkeyPatch
) -> None:
    upkeep = memory_by_subject.upkeep
    heard: list[Change] = []
    put = live.put
    monkeypatch.setattr(live, "put", lambda one: (heard.append(one), put(one)))
    change = Change("memory", project_id=upkeep.project.project_id)
    await upkeep.write(FEES, GATES, FEES)
    run, _ = await memory_by_subject.begin()
    heard.clear()
    await run.told(_directory(_subject(words="fees gates")))
    assert heard == [change]
    heard.clear()
    await run.family.finish(run.root)
    assert change in heard


async def test_a_size_of_0_leaves_the_directory_out(
    memory_by_subject: Sorted, projects: Projects
) -> None:
    upkeep = memory_by_subject.upkeep
    await upkeep.write(FEES, GATES, FEES)
    await memory_by_subject.write(_subject(words="fees gates"))
    await projects.change(upkeep.project.project_id, directory_size=0)
    await upkeep.write(FEES)
    assert len(await upkeep.runs()) == 1
    assert "entries of the project: 4" in await memory_by_subject.told()
    assert (await memory_by_subject.shown())["by_subject"] is None
