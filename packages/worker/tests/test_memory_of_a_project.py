"""A point goes from an agent up to its project and down to an agent of another thread.

The server, the worker and the types of the example are real. A stand-in takes the
place of every model.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable, Generator
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
import pytest

pytestmark = pytest.mark.example_config

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
Call = tuple[str, dict[str, Any]]
Play = Generator[list[Call] | str, str]
MakeCast = Callable[[list[Callable[[str], Play]]], Any]

ROUNDED = "Fees are rounded up to the next half hour."
# Each of these is stopped at another place on its way.
LEFT_BY_AGENT = "The folder of the fees has two files."
LEFT_BY_COORDINATOR = "The draft of the fees for May is empty."
BLOCKED = "The fees do not hold for motorbikes."
# Every one of them holds half of these words.
WORDS = "fees rounded"


def _number(text: str, told: str) -> int:
    """Find the number of the point that a list gives with a text."""
    (line,) = [one for one in told.splitlines() if text in one]
    found = re.search(r"- (\d+),", line)
    assert found is not None, line
    return int(found[1])


def _mark(kind: str, text: str, **more: Any) -> Call:
    return "mark_point", {
        "kind": kind,
        "text": text,
        "reason": "It matters.",
        "line": "Read it first.",
    } | more


class Memory:
    """The memory of one project, seen through the API as a person sees it."""

    def __init__(self, api: httpx.AsyncClient, project: str) -> None:
        self._api = api
        self._project = f"/api/projects/{project}"

    async def rests(self, runs: int) -> None:
        """Wait until so many runs were entered and all have finished."""
        async with asyncio.timeout(30):
            while True:
                states = [one["state"] for one in await self._get("/api/runs")]
                if len(states) == runs and set(states) == {"finished"}:
                    return
                assert not {"failed", "stopped"} & set(states)
                await asyncio.sleep(0.05)

    async def entries(self) -> dict[str, dict[str, Any]]:
        """Return each point of the project by its text."""
        page = await self._get(f"{self._project}/points")
        return {one["text"]: one for one in page["points"]}

    async def in_run(self, run_id: str) -> dict[str, list[dict[str, Any]]]:
        found: dict[str, list[dict[str, Any]]] = {}
        for one in await self._get(f"/api/runs/{run_id}/points"):
            found.setdefault(one["text"], []).append(one)
        return found

    async def block(self, number: int) -> None:
        body = {"reason": "That is wrong."}
        answer = await self._api.post(f"/api/points/{number}/block", json=body)
        assert answer.status_code == 200, answer.text

    async def begun(self, run_id: str) -> dict[str, str | None]:
        """Return what each agent of a run got from the memory with its task."""
        events = await self._get(f"/api/runs/{run_id}/events")
        begun = [one["data"] for one in events if one["kind"] == "agent_started"]
        texts = {one["agent"]: one["from_memory"] for one in begun}
        return {name: text and text["text"] for name, text in texts.items()}

    async def enter(self, thread: str, task: str, kind: str) -> str:
        """Open a thread, enter a run there and return its id."""
        path, body = f"{self._project}/threads", {"title": thread}
        opened = (await self._api.post(path, json=body)).json()
        body = {"task": task, "type": kind}
        path = f"/api/threads/{opened['id']}/runs"
        return str((await self._api.post(path, json=body)).json()["id"])

    async def _get(self, path: str) -> Any:
        return (await self._api.get(path)).json()


@pytest.fixture
def config_folder(config_folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # A console folds its summaries early.
    monkeypatch.setenv("OFFICINA_SERVER_SUMMARIES_OF_RUNS", "200")
    return config_folder


def _reader(_: str) -> Play:
    yield [
        _mark("decision", ROUNDED, evidence=[{"sort": "file", "text": "fees.txt:1"}]),
        _mark("fact", LEFT_BY_AGENT),
        _mark("fact", LEFT_BY_COORDINATOR),
        _mark("fact", BLOCKED),
    ]
    yield "They are rounded."


def _leads_to_the_reader(_: str) -> Play:
    said = yield [("spawn_agent", {"type": "reader", "task": "Read about fees."})]
    left = {"points": [_number(LEFT_BY_AGENT, said)], "reason": "Anybody sees it."}
    yield [
        ("take_in_point", {"point": _number(text, said)})
        for text in (ROUNDED, LEFT_BY_COORDINATOR, BLOCKED)
    ] + [("leave_points", left)]
    yield "Up to the next half hour."


def _decides(told: str) -> Play:
    assert "points are offered" in told
    left = {"points": [_number(LEFT_BY_COORDINATOR, told)], "reason": "It is a draft."}
    yield [
        ("take_in_point", {"point": _number(text, told), "reason": "All need it."})
        for text in (ROUNDED, BLOCKED)
    ] + [("leave_points", left)]
    yield [("end_run", {"answer": "Two are in.", "summary": "Two are in."})]


def _has_nothing_to_decide(told: str) -> Play:
    assert "points are offered" not in told
    yield [("end_run", {"answer": "All is well.", "summary": "All is well."})]


class Gates:
    """The agents of another thread. They look for what the first one left."""

    def __init__(self, entry: int, hidden: list[int]) -> None:
        # The entry that they can find, and points that they must not get.
        self._entry, self._hidden = entry, hidden
        self.handed_up = ""
        self.found: list[str] = []
        # Each point on the way down from the entry, with what the agent read.
        self.way: list[tuple[int, str]] = []
        self.refused: list[str] = []
        self.on_the_web: list[str] = []

    def plays(self) -> dict[str, Callable[[str], Play]]:
        return {
            "Look at the gates.": self._leads,
            "Look as reviewer.": self._reviews,
            "Look as web-researcher.": self._searches_the_web,
        }

    def _leads(self, _: str) -> Play:
        self.handed_up = yield [
            ("spawn_agent", {"type": kind, "task": f"Look as {kind}."})
            for kind in ("reviewer", "web-researcher")
        ]
        yield "They looked."

    def _reviews(self, _: str) -> Play:
        self.found.append((yield [("search_memory", {"words": WORDS})]))
        self.found.append((yield [("list_points", {"level": "project"})]))
        number: int | None = _number(ROUNDED, self.found[0])
        while number is not None:
            said = yield [("read_point", {"point": number})]
            self.way.append((number, said))
            below = re.search(r"made from point (\d+)", said)
            number = None if below is None else int(below[1])
        for one in (*self._hidden, 999_999):
            said = yield [("read_point", {"point": one})]
            self.refused.append(said.replace(str(one), "N"))
        yield "It is rounded."

    def _searches_the_web(self, told: str) -> Play:
        self.on_the_web.append(told)
        for level in ("tree", "thread", "project"):
            self.on_the_web.append((yield [("list_points", {"level": level})]))
        said = yield [("read_point", {"point": self._entry})]
        self.refused.append(said.replace(str(self._entry), "N"))
        yield "The web says nothing."


async def test_a_point_reaches_an_agent_of_another_thread_and_a_dropped_one_nobody(
    api: httpx.AsyncClient,
    console: Console,
    run_worker: RunWorker,
    tmp_path: Path,
    make_cast: MakeCast,
) -> None:
    (project,) = (await api.get("/api/projects")).json()
    memory = Memory(api, project["id"])
    cast = make_cast([_decides, _has_nothing_to_decide])
    cast.plays = {
        "How are fees rounded?": _leads_to_the_reader,
        "Read about fees.": _reader,
    }
    async with run_worker(cast, tmp_path):
        first = await memory.enter("Fees", "How are fees rounded?", "researcher")
        await memory.rests(1)
        await console.say("What did it find?")
        await memory.rests(2)
        entries = await memory.entries()
        assert {text: one["state"] for text, one in entries.items()} == {
            ROUNDED: "in_use",
            LEFT_BY_COORDINATOR: "left_out",
            BLOCKED: "in_use",
        }
        await memory.block(entries[BLOCKED]["id"])
        marked = await memory.in_run(first)
        # What another thread must not get is asked for by its number too.
        gates = Gates(
            entries[ROUNDED]["id"],
            [entries[text]["id"] for text in (LEFT_BY_COORDINATOR, BLOCKED)]
            + [one["id"] for one in marked[LEFT_BY_AGENT]],
        )
        cast.plays = gates.plays()
        run = await memory.enter("Gates", "Look at the gates.", "researcher")
        await memory.rests(3)
        await console.say("And what about the gates?")
        await memory.rests(4)

    for told in gates.found:
        assert ROUNDED in told
        for text in (LEFT_BY_AGENT, LEFT_BY_COORDINATOR, BLOCKED):
            assert text not in told
    # From the entry over the thread and the researcher down to the one who found it.
    entry, _, *in_run = [number for number, _ in gates.way]
    assert entry == entries[ROUNDED]["id"]
    assert in_run == sorted((one["id"] for one in marked[ROUNDED]), reverse=True)
    assert len(in_run) == 2
    assert "fees.txt:1" in gates.way[-1][1]
    # Each of them gets the answer for a number that does not exist, and so does the
    # agent on the web for the entry in use.
    assert len(gates.refused) == 5
    assert len(set(gates.refused)) == 1
    assert ROUNDED not in " ".join(gates.on_the_web)
    assert ROUNDED not in gates.handed_up
    begun = await memory.begun(run)
    assert begun["web-researcher"] is None
    assert "read_point returns one in full" in str(begun["reviewer"])


async def test_a_run_that_folds_offers_a_point_and_the_next_one_decides(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    tmp_path: Path,
    make_cast: MakeCast,
) -> None:
    def says_much(_: str) -> Play:
        yield [("end_run", {"answer": "Yes.", "summary": "Use the comma. " * 10})]

    def folds(told: str) -> Play:
        assert "belongs in the memory of the project" in told
        assert "Use the comma." in told
        said = yield [("search_memory", {"words": "comma amounts"})]
        assert "Amounts" not in said
        yield [_mark("convention", "Amounts have a comma.")]
        yield [("end_fold", {"summary": "The person wants the comma."})]

    def decides(told: str) -> Play:
        number = _number("Amounts have a comma.", told)
        yield [("take_in_point", {"point": number, "reason": "The person said so."})]
        yield [("end_run", {"answer": "It is in.", "summary": "It is in."})]

    await open_line(name="fees")
    (project,) = (await api.get("/api/projects")).json()
    memory = Memory(api, project["id"])
    threads = (await api.get(f"/api/projects/{project['id']}/threads")).json()
    (console_id,) = [one["id"] for one in threads if one["short"] == "console"]
    console = f"/api/threads/{console_id}/runs"
    async with run_worker(make_cast([says_much, says_much, folds, decides]), tmp_path):
        await api.post(console, json={"task": "Use a comma."})
        await memory.rests(1)
        await api.post(console, json={"task": "Everywhere."})
        await memory.rests(3)
        (offer,) = (await memory.entries()).values()
        assert offer["state"] == "offered"
        line = (await api.get(console)).json()
        assert line[-1]["folds_to"] is not None
        assert offer["found_by"]["run_id"] == line[-1]["id"]
        await api.post(console, json={"task": "Go on."})
        await memory.rests(4)
    (entry,) = (await memory.entries()).values()
    assert (entry["id"], entry["state"]) == (offer["id"], "in_use")
    assert [one["by"] for one in entry["steps"]][-1] == "coordinator"


class Console:
    """The console of a project, in which a person writes and answers."""

    def __init__(self, api: httpx.AsyncClient, project: str, path: str) -> None:
        self._api = api
        self._project = project
        self._path = path

    async def say(self, text: str) -> None:
        answer = await self._api.post(self._path, json={"task": text})
        assert answer.status_code == 201, answer.text

    async def question(self) -> dict[str, Any]:
        """Wait until the coordinator asks, and return what it asks."""
        asked = {"project": self._project}
        async with asyncio.timeout(30):
            while not (
                found := await self._api.get("/api/waiting", params=asked)
            ).json():
                await asyncio.sleep(0.05)
        return dict(found.json()[0])

    async def answer(self, question: dict[str, Any], text: str) -> None:
        path = f"/api/agents/{question['agent_id']}/answer"
        answer = await self._api.post(path, json={"answer": text})
        assert answer.status_code == 204, answer.text


@pytest.fixture
async def console(api: httpx.AsyncClient, open_line: OpenLine) -> Console:
    """The console of a project that hears of what its threads leave."""
    await open_line(name="fees", notices=True)
    (project,) = (await api.get("/api/projects")).json()
    threads = (await api.get(f"/api/projects/{project['id']}/threads")).json()
    (console_id,) = [one["id"] for one in threads if one["short"] == "console"]
    return Console(api, project["id"], f"/api/threads/{console_id}/runs")


async def test_a_person_decides_while_the_run_of_the_console_waits(
    api: httpx.AsyncClient,
    console: Console,
    run_worker: RunWorker,
    tmp_path: Path,
    make_cast: MakeCast,
) -> None:
    heard: list[str] = []

    def finds(_: str) -> Play:
        yield [_mark("decision", ROUNDED), _mark("fact", BLOCKED)]
        yield "Two points."

    def asks(told: str) -> Play:
        rounded, wrong = _number(ROUNDED, told), _number(BLOCKED, told)
        yield [("ask_about_point", {"point": rounded, "question": "Does it hold?"})]
        yield [("ask_above", {"question": "Which cars?", "tried": "I read it."})]
        # Both were decided meanwhile, one of them without a question.
        for number in (rounded, wrong):
            heard.append((yield [("take_in_point", {"point": number})]))
        heard.append((yield [("list_points", {"level": "offered"})]))
        heard.append((yield [("search_memory", {"words": WORDS})]))
        yield [("end_run", {"answer": "All cars.", "summary": "All cars."})]

    def hears(told: str) -> Play:
        heard.append(told)
        yield [("end_run", {"answer": "I know.", "summary": "I know."})]

    (project,) = (await api.get("/api/projects")).json()
    memory = Memory(api, project["id"])
    cast = make_cast([asks, hears])
    cast.plays = {"Read about fees.": finds}
    async with run_worker(cast, tmp_path):
        await memory.enter("Fees", "Read about fees.", "researcher")
        await memory.rests(1)
        await console.say("What did it find?")
        question = await console.question()
        entries = await memory.entries()
        for text, verdict in ((ROUNDED, "take"), (BLOCKED, "leave")):
            path = f"/api/points/{entries[text]['id']}/decision"
            decided = await api.post(path, json={"answer": verdict, "reason": "Sure."})
            assert decided.status_code == 200, decided.text
        # It holds at once, before anybody answers the coordinator.
        states = {text: one["state"] for text, one in (await memory.entries()).items()}
        assert states == {ROUNDED: "in_use", BLOCKED: "left_out"}
        await console.answer(question, "All of them.")
        await memory.rests(2)
        await console.say("Go on.")
        await memory.rests(3)
    taken, left, offered, found, later = heard
    assert "It was taken in, by a person. The reason was: Sure." in taken
    assert "It was left out, by a person. The reason was: Sure." in left
    assert not {ROUNDED, BLOCKED} & set(offered.splitlines())
    assert ROUNDED in found
    assert BLOCKED not in found
    # The next run is told what the person decided on the question.
    assert ROUNDED in later


async def test_the_coordinator_puts_right_what_a_file_shows_to_be_wrong(
    api: httpx.AsyncClient,
    console: Console,
    run_worker: RunWorker,
    tmp_path: Path,
    make_cast: MakeCast,
) -> None:
    dot, comma = "An amount has a dot.", "An amount has a comma."
    one, two = "An amount has one decimal place.", "An amount has two decimal places."
    shown = {"evidence": [{"sort": "file", "text": "fees.txt:1"}]}
    (project,) = (await api.get("/api/projects")).json()
    wrong = {}
    for text in (dot, one):
        path, body = f"/api/projects/{project['id']}/points", {"kind": "fact"}
        written = await api.post(path, json=body | {"text": text})
        assert written.status_code == 201, written.text
        wrong[text] = written.json()["id"]

    def finds(_: str) -> Play:
        yield [_mark("fact", comma, corrects=wrong[dot], **shown)]
        yield "The files have a comma."

    def puts_right(told: str) -> Play:
        (offer,) = [line for line in told.splitlines() if comma in line]
        assert "It rests on: file fees.txt:1." in offer
        assert f"it takes the place of entry {wrong[dot]}." in offer
        said = {"point": _number(comma, told), "reason": "fees.txt shows it."}
        # Nobody offers anything on the other entry.
        yield [
            ("take_in_point", said),
            _mark("fact", two, corrects=wrong[one], **shown),
        ]
        yield [("end_run", {"answer": "Two are put right.", "summary": "Two."})]

    memory = Memory(api, project["id"])
    cast = make_cast([puts_right])
    cast.plays = {"Read about fees.": finds}
    async with run_worker(cast, tmp_path):
        await memory.enter("Fees", "Read about fees.", "reviewer")
        await memory.rests(1)
        await console.say("What did it find?")
        await memory.rests(2)
    entries = await memory.entries()
    assert {text: point["state"] for text, point in entries.items()} == {
        dot: "out_of_date",
        one: "out_of_date",
        comma: "in_use",
        two: "in_use",
    }
    assert entries[dot]["replaced_by"] == entries[comma]["id"]
    assert entries[one]["replaced_by"] == entries[two]["id"]
    # A person has to decide on neither of them.
    for path in ("/api/waiting", "/api/waiting/points"):
        assert (await api.get(path)).json() == []


async def test_a_thread_with_many_entries_is_given_up(
    api: httpx.AsyncClient,
    console: Console,
    run_worker: RunWorker,
    tmp_path: Path,
    make_cast: MakeCast,
) -> None:
    heard: list[str] = []

    def finds(told: str) -> Play:
        run = "first" if told.endswith("Read once.") else "second"
        yield [
            _mark("fact", f"Fee {number} of the {run} run. " + "It is long. " * 40)
            for number in range(20)
        ]
        yield "Twenty."

    def takes_all(_: str) -> Play:
        listed = yield [("list_points", {"level": "offered"})]
        while numbers := re.findall(r"(?m)^- (\d+),", listed):
            yield [("take_in_point", {"point": int(one)}) for one in numbers]
            listed = yield [("list_points", {"level": "offered"})]
        yield [("end_run", {"answer": "All are in.", "summary": "All are in."})]

    def gives_up(_: str) -> Play:
        given = {"thread": "fees", "take_result": False}
        heard.append((yield [("close_thread", given)]))
        yield [("end_run", {"answer": "It is closed.", "summary": "It is closed."})]

    def looks(_: str) -> Play:
        heard.append((yield [("list_points", {"level": "project"})]))
        yield "They are of no use."

    (project,) = (await api.get("/api/projects")).json()
    memory = Memory(api, project["id"])
    cast = make_cast([takes_all, takes_all, gives_up])
    cast.plays = {"Read once.": finds, "Read twice.": finds}
    async with run_worker(cast, tmp_path):
        await memory.enter("Fees", "Read once.", "researcher")
        await memory.rests(1)
        await console.say("What did it find?")
        await memory.rests(2)
        threads = (await api.get(f"/api/projects/{project['id']}/threads")).json()
        (thread,) = [one["id"] for one in threads if one["short"] == "fees"]
        path = f"/api/threads/{thread}/runs"
        await api.post(path, json={"task": "Read twice.", "type": "researcher"})
        await memory.rests(3)
        await console.say("And what did it find now?")
        await memory.rests(4)
        await console.say("Give the thread up.")
        await memory.rests(5)
        cast.plays = {"What is known?": looks}
        await memory.enter("Gates", "What is known?", "reviewer")
        await memory.rests(6)
    closed, listed = heard
    # The coordinator is told of the newest ones and how to read the others.
    begin = "- .*, fact: Fee [0-9]+ of the (?:first|second) run"
    told = re.findall(begin, closed)
    assert 20 < len(told) < 40
    assert f"{40 - len(told)} more are left out here. list_points lists them" in closed
    # An agent of another thread sees of each that its work is missing.
    entries = [one for one in listed.splitlines() if "of the project: Fee" in one]
    assert 0 < len(entries) < 40
    assert all("Its thread was given up" in one for one in entries)
    assert f"{40 - len(entries)} more follow. Ask again with" in listed
