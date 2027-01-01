"""The coordinator changes the instructions of its project when a person asks for it."""

from __future__ import annotations

from typing import Any

import pytest

from benethos_officina_common.messaging.console import ChangeInstructions
from benethos_officina_common.messaging.turns import MAX_INSTRUCTIONS
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.runs.live import Live

NOBODY = "No person asked for this in this run. Suggest it in your answer."
NEW_UNSEEN = (
    "The person has not seen these words in this run. Ask with ask_above and give them"
    " word for word."
)
OLD_UNSEEN = (
    "The person has not seen in this run what would go. Ask with ask_above and give the"
    " passage and the new text word for word."
)
CHANGED = "The instructions of the project are changed."


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


class Instructions:
    """The instructions of the project, and the coordinator that changes them."""

    def __init__(self, coordinator: Any, project: Any, projects: Projects) -> None:
        self._coordinator = coordinator
        self._project = project
        self._projects = projects

    async def change(self, new: str, passage: str | None = None) -> str:
        call = self._coordinator.call(ChangeInstructions(new=new, passage=passage))
        return str(await self._coordinator.send(call))

    async def are(self, text: str) -> None:
        async with self._project.database.transaction() as data:
            fields = {"instructions": text}
            await data.projects.change(self._project.project_id, fields)

    async def now(self) -> str:
        return (await self._projects.one(self._project.project_id)).instructions


@pytest.fixture
def instructions(coordinator: Any, project: Any, projects: Projects) -> Instructions:
    return Instructions(coordinator, project, projects)


async def test_the_words_of_a_person_come_at_the_end(
    instructions: Instructions, coordinator: Any
) -> None:
    await coordinator.begin("From now on, answer in German.  Use\nshort sentences.")
    first = await instructions.change("Answer in German.")
    assert first.startswith(CHANGED)
    assert first.endswith("There were none before.")
    second = await instructions.change("Use short sentences.")
    # The earlier text is stored nowhere else.
    assert second.endswith("Before that they were:\n\nAnswer in German.")
    assert await instructions.now() == "Answer in German.\n\nUse short sentences."
    assert await instructions.change("Answer in English.") == NEW_UNSEEN
    # A part of a word is not the word.
    assert await instructions.change("Use short sentence") == NEW_UNSEEN
    assert await instructions.change("  ") == "There is no text to add."


async def test_a_passage_goes_when_the_person_has_seen_it(
    instructions: Instructions, coordinator: Any
) -> None:
    await instructions.are("- Answer in English.\n- Use tabs.\n\nTest a lot.")
    await coordinator.begin("Agents shall answer in German.")
    german, english = "Answer in German.", "Answer in English."
    assert await instructions.change(german, english) == OLD_UNSEEN
    await coordinator.asks(
        "Shall this go:\n\n> - Answer in English.\n\nand this take its place:\n\n"
        "> - Answer in German.",
        "Yes.",
    )
    assert (await instructions.change(german, english)).startswith(CHANGED)
    assert await instructions.now() == (
        "- Answer in German.\n- Use tabs.\n\nTest a lot."
    )
    assert await instructions.change("", "- Use tabs.") == OLD_UNSEEN
    await coordinator.gets("Take out the line: use tabs")
    assert (await instructions.change("", "- Use tabs.")).startswith(CHANGED)
    assert await instructions.now() == "- Answer in German.\n\nTest a lot."


@pytest.mark.parametrize(
    ("before", "passage", "after"),
    [
        ("One. Two. Three.", "Two.", "One. Three."),
        ("One.\n\nTwo.\n\nThree.", "Two.", "One.\n\nThree."),
        ("One.\r\nTwo.\r\nThree.", "Two.", "One.\nThree."),
        ("Two.\n\nThree.", "Two.", "Three."),
        ("One.\n\nTwo.", "Two.", "One."),
        ("Two.", "Two.", ""),
        # The first and the last sentence of a line.
        ("Two. Three.", "Two.", "Three."),
        ("One.\n\nTwo.  Three.", "Two.", "One.\n\nThree."),
        ("- Two. Three.\n- Four.", "Two.", "- Three.\n- Four."),
        ("  - Two. Three.", "Two.", "  - Three."),
        ("One. Two.\n\nThree.", "Two.", "One.\n\nThree."),
        ("One. Two.", "Two.", "One."),
    ],
)
async def test_no_gap_stays_where_a_passage_was(
    instructions: Instructions, coordinator: Any, before: str, passage: str, after: str
) -> None:
    await instructions.are(before)
    await coordinator.begin("Take out: Two.")
    assert (await instructions.change("", passage)).startswith(CHANGED)
    assert await instructions.now() == after


async def test_a_passage_stands_there_once(
    instructions: Instructions, coordinator: Any
) -> None:
    await instructions.are("Test it. Then test it.")
    await coordinator.begin("Take out: test it.")
    assert await instructions.change("", "est it.") == (
        "The passage stands in the instructions more than once. Give more of the text"
        " around it."
    )
    missing = "The passage does not stand in the instructions."
    assert await instructions.change("", "Test nothing.") == missing
    assert await instructions.change("", " ") == missing
    same = "The instructions of the project say this already."
    assert await instructions.change("Then test it.", "Then test it.") == same


@pytest.mark.parametrize(
    ("passage", "new"),
    [("not", ""), ("push", "pull"), ("Do not push", "Push"), ("push to main.", "")],
)
async def test_a_part_of_a_sentence_does_not_change_alone(
    instructions: Instructions, coordinator: Any, passage: str, new: str
) -> None:
    before = "Do not push to main.\n\nAnswer briefly."
    await instructions.are(before)
    await coordinator.begin(f"I do not see why. Say: {passage} {new}")
    assert "the whole sentence or the whole line" in await instructions.change(
        new, passage
    )
    assert await instructions.now() == before
    # The person has to have read the sentence itself.
    whole = "Do not push to main."
    assert await instructions.change("", whole) == OLD_UNSEEN
    await coordinator.asks(f"Shall this go: {whole}", "Yes.")
    assert (await instructions.change("", whole)).startswith(CHANGED)
    assert await instructions.now() == "Answer briefly."


@pytest.mark.parametrize(
    ("before", "passage"),
    [
        ("Do not\npush to main.", "Do not"),
        ("Do not\npush to main.", "push to main."),
        ("- Do not\n  push to main.", "Do not"),
        ("Never\nPush to main.\nAsk first.", "Never"),
        ("Be brief. Do not\npush to main.", "push to main."),
    ],
)
async def test_a_line_of_a_longer_sentence_does_not_change_alone(
    instructions: Instructions, coordinator: Any, before: str, passage: str
) -> None:
    await instructions.are(before)
    await coordinator.begin(f"Take out: {passage}")
    refused = await instructions.change("", passage)
    assert "A sentence can go on in the next line." in refused
    assert await instructions.now() == before


@pytest.mark.parametrize(
    ("before", "passage", "after"),
    [
        ("Do not\npush to main.\nAsk first.", "Do not\npush to main.", "Ask first."),
        ("# Rules\nAsk first.", "Ask first.", "# Rules"),
        ("Ask first:\n- Ada\n- Bo", "- Ada", "Ask first:\n- Bo"),
        ("- Use tabs\n- Ask first", "- Use tabs", "- Ask first"),
        ("**Ask first.**\nUse tabs.", "**Ask first.**", "Use tabs."),
        ("Use tabs\n\nAsk first", "Use tabs", "Ask first"),
    ],
)
async def test_a_whole_sentence_and_a_whole_line_can_go(
    instructions: Instructions, coordinator: Any, before: str, passage: str, after: str
) -> None:
    await instructions.are(before)
    await coordinator.begin(f"Take out: {passage}")
    assert (await instructions.change("", passage)).startswith(CHANGED)
    assert await instructions.now() == after


async def test_nothing_changes_without_a_person(
    instructions: Instructions, coordinator: Any, project: Any
) -> None:
    await project.leave(await project.thread_of_coordinator(), "Answer in German.")
    await coordinator.begin_by_notice()
    assert await instructions.change("Answer in German.") == NOBODY
    await coordinator.gets("Yes, do that.")
    # Only a thread wrote the words so far.
    assert await instructions.change("Answer in German.") == NEW_UNSEEN
    assert await instructions.now() == ""


async def test_a_yes_replies_to_the_answer_before(
    instructions: Instructions, coordinator: Any
) -> None:
    await coordinator.begin("Use short sentences. What else would help?")
    offer = 'Shall I add "Answer in German." to the instructions?'
    await coordinator.family.finish(coordinator.id, offer)
    await coordinator.begin("Yes.")
    assert (await instructions.change("Answer in German.")).startswith(CHANGED)
    # What the person wrote in an earlier run was meant for that run.
    assert await instructions.change("Use short sentences.") == NEW_UNSEEN


async def test_some_texts_have_no_place_there(
    instructions: Instructions, coordinator: Any
) -> None:
    secret = "The password is " + "abcd1234efgh"  # pragma: allowlist secret
    long = "word " * (MAX_INSTRUCTIONS // 5) + "end"
    await coordinator.begin(f"{secret}\n\n{long}")
    assert "seems to hold" in await instructions.change(secret)
    assert await instructions.change(long) == (
        f"The instructions would have {len(long)} characters. They have at most"
        f" {MAX_INSTRUCTIONS}. Ask the person what can go."
    )
    assert await instructions.now() == ""


async def test_who_looks_at_the_project_hears_of_it(
    instructions: Instructions, coordinator: Any, project: Any, live: Live
) -> None:
    await coordinator.begin("Answer in German.")
    with live.changes() as changes:
        await instructions.change("Answer in German.")
        change = await changes.next()
    assert (change.what, change.project_id) == ("project", project.project_id)
