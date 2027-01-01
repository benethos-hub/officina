import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point, PointPage, PointStep } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aPoint,
  aPointPage,
  aPointQuestion,
  aProject,
  aThread,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { entriesFrom } from "./address";
import { ENGINEER, anEntry, step } from "./fakeEntries";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const POINTS = "/api/projects/parking/points";
const IN_USE = `${POINTS}?state=in_use`;

/** The page of the memory with the entries in use. */
async function open(points: Point[], changes: Partial<PointPage> = {}) {
  server.gives.set(IN_USE, aPointPage(points, changes));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function rows() {
  const list = page().queryByRole("list", { name: "Entries" });
  return [...(list?.querySelectorAll<HTMLDetailsElement>("details") ?? [])];
}

/** What each row says before it is opened: its kind, its words and the lines below. */
function lines() {
  return rows().map((row) => [
    row.querySelector("summary .name")?.textContent,
    ...[...(row.querySelector("summary .text")?.childNodes ?? [])].map(
      (part) => part.textContent,
    ),
  ]);
}

async function press(name: string | RegExp) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

test("a memory that holds nothing says how something gets there", async () => {
  await open([]);
  const tab = page().getByRole("link", { name: "Memory" });
  expect(tab.getAttribute("aria-current")).toBe("page");
  expect(document.title).toBe("Memory of parking - Officina");
  const nothing = page().getByText(/^This project has learned nothing yet. When a thread/);
  const more = page().getByText("How the memory works").closest("details");
  expect(more?.open).toBe(true);
  // It stands in front of the long explanation.
  expect(nothing.nextElementSibling).toBe(more);
  // There is nothing to filter.
  expect(page().queryByRole("searchbox")).toBeNull();
  // The first entry stands there by itself.
  server.gives.set(IN_USE, aPointPage([anEntry(5)]));
  await tell({ what: "memory", project_id: "trains" });
  expect(rows()).toHaveLength(0);
  await tell({ what: "memory", project_id: "parking" });
  expect(rows()).toHaveLength(1);
  expect(page().getByRole("searchbox", { name: "Find in the memory" })).toBeTruthy();
});

test("an entry says where it comes from and whether its work is in the project", async () => {
  const warning = anEntry(9, { kind: "warning", text: "Give the column a format." });
  await open([
    warning,
    anEntry(8, { work_missing: "not_in" }),
    anEntry(7, { work_missing: "given_up" }),
    anEntry(6, { steps: [step("handed_on", "server", 10)] }),
    anEntry(5, { found_by: null, made_from: null, steps: [step("written", "person", 10)] }),
  ]);
  const [first, ...others] = lines();
  expect(first?.slice(0, 2)).toEqual(["Warning", "Give the column a format."]);
  const made = new Date(warning.created_at).toLocaleString();
  expect(first?.[2]).toBe(`From the thread Monthly report, ${made}`);
  const [missing, givenUp, ofConsole, ofPerson] = others.map((line) => line[2]);
  expect(missing).toMatch(/^From the thread Monthly report, .*Its result is not brought in yet\.$/);
  expect(givenUp).toMatch(/It was closed without its result, .* not part of the project\.$/);
  expect(ofConsole).toMatch(/^From the console, /);
  expect(ofPerson).toMatch(/^Written by a person, /);
});

test("an entry says when an agent needs it, below its words", async () => {
  const needed = "Read before you add up fees.";
  await open([anEntry(9, { line: needed }), anEntry(8)]);
  const [first, second] = lines();
  expect(first?.slice(0, 3)).toEqual(["Fact", "point 9", `When needed: ${needed}`]);
  expect(first?.[3]).toMatch(/^From the thread /);
  expect(second?.[2]).toMatch(/^From the thread /);
});

test("an entry says when it was last changed, once something was", async () => {
  const taken = [step("offered", "server", 10), step("put_to_use", "coordinator", 12)];
  const pinned = step("pinned", "person", 40);
  await open([
    anEntry(9, { steps: taken }),
    anEntry(8, { steps: [...taken, pinned] }),
    anEntry(7, { steps: [...taken, pinned], work_missing: "not_in" }),
  ]);
  const [same, changed, missing] = lines().map((line) => line[2]);
  expect(same).not.toContain("changed");
  const day = new Date(pinned.time).toLocaleString();
  expect(changed).toMatch(/^From the thread Monthly report, .*, changed /);
  expect(changed?.endsWith(`, changed ${day}`)).toBe(true);
  expect(missing?.endsWith(`${day}. Its result is not brought in yet.`)).toBe(true);
});

test("an entry opens to why it is there and how it got here", async () => {
  const handing = step("handed_on", "server", 9);
  const marked = step("marked", "agent", 5, { agent: ENGINEER });
  const original = aPoint(3, {
    text: "openpyxl writes a date as a number.",
    agent: ENGINEER,
    found_by: ENGINEER,
    steps: [marked, handing],
  });
  const ofThread = aPoint(4, {
    ...original,
    id: 4,
    level: "thread",
    agent: null,
    made_from: 3,
    steps: [handing],
  });
  const entry = anEntry(5, {
    kind: "warning",
    text: "Give the column a format.",
    reason: "A day read 46355.",
    evidence: [{ sort: "file", text: "report.py:42" }],
    steps: [
      step("offered", "server", 10),
      step("put_to_use", "coordinator", 12, {
        run_id: "console-2",
        reason: "It hits every table.",
        words_before: "openpyxl writes a date as a number.",
      }),
    ],
  });
  server.gives.set("/api/points/5", { ...entry, originals: [ofThread, original] });
  await open([entry]);
  const [row] = rows();
  // What it was made from is loaded when a person looks at it.
  expect(server.asked).not.toContain("/api/points/5");
  if (row === undefined) throw new Error("no row");
  row.open = true;
  fireEvent(row, new Event("toggle"));
  await settle();
  const names = [...row.querySelectorAll("dt")].map((name) => [
    name.textContent,
    name.nextElementSibling?.textContent,
  ]);
  expect(names.slice(0, -1)).toEqual([
    ["Why", "A day read 46355."],
    ["Rests on", "the file report.py:42"],
    ["Marked by", "engineer, run 2 of Monthly report"],
    ["Number", "5"],
  ]);
  expect(names.at(-1)?.[0]).toBe("How it got here");
  const story = within(within(row).getByRole("list", { name: "What was done with it" }));
  const [first, second, ...more] = story.getAllByRole("listitem");
  expect(more).toHaveLength(0);
  expect(first?.textContent).toMatch(/^engineer marked it, in these words/);
  expect(first?.querySelector(".quoted")?.textContent).toBe(
    "openpyxl writes a date as a number.",
  );
  expect(second?.textContent).toMatch(/^The coordinator took it into the memory/);
  expect(second?.textContent).toMatch(/It hits every table\.$/);
  const ways = [...row.querySelectorAll("a")].map((link) => [
    link.textContent,
    link.getAttribute("href"),
  ]);
  expect(ways).toEqual([
    ["run 2", "#/runs/run-2/3"],
    ["Monthly report", "#/threads/report"],
    ["engineer", "#/runs/run-2/3"],
    ["The coordinator", "#/runs/console-2"],
  ]);
});

test("what no agent reads says why", async () => {
  const by_state = { in_use: 0, offered: 1, left_out: 2, out_of_date: 3, blocked: 3 };
  await open([], { by_state });
  expect(page().getByText("No entry is in use.")).toBeTruthy();
  function give(state: Point["state"], ...steps: PointStep[][]) {
    const points = steps.map((some, index) => anEntry(9 - index, { state, steps: some }));
    server.gives.set(`${POINTS}?state=${state}`, aPointPage(points, { by_state }));
  }
  const why = () => lines().map((line) => line[2]);

  give("left_out", [step("left_out", "coordinator", 12, { reason: "It matters to nobody." })], [
    step("left_out", "person", 12),
  ]);
  await press("Left out 2");
  const [reason, without] = why();
  expect(reason).toBe("Left out: It matters to nobody.");
  expect(without).toMatch(/^From the thread Monthly report/);
  expect(page().queryByText("How the memory works")).toBeNull();

  give(
    "out_of_date",
    [step("replaced", "coordinator", 12, { reason: "The accountant said it." })],
    // Whatever is done to it later, the line says what took it out of use.
    [
      step("out_of_date", "coordinator", 12, { reason: "The city sends no list." }),
      step("original_removed", "person", 14),
    ],
    [step("offered", "server", 10), step("out_of_date", "server", 11)],
  );
  await press("Out of date 3");
  // Below that stands where it comes from, as in every row.
  expect(lines()[0]?.[3]).toMatch(/^From the thread Monthly report, .*, changed /);
  expect(why()).toEqual([
    "Out of date: another one took its place.",
    "Out of date: The city sends no list.",
    "Out of date: a later run of its thread put it right.",
  ]);

  give(
    "blocked",
    [step("blocked", "person", 12, { reason: "Only the signs." })],
    [step("blocked", "person", 12)],
    [step("blocked", "server", 12, { reason: "Point 9 says the same and is blocked." })],
  );
  await press("Blocked 3");
  expect(why()).toEqual([
    "Blocked by a person: Only the signs.",
    "Blocked by a person.",
    "Blocked by the server: Point 9 says the same and is blocked.",
  ]);
});

test("the server filters the entries by their state, their kind and their words", async () => {
  await open([anEntry(5, { text: "The fee is rounded." })]);
  const look = () => page().getByRole("list", { name: "Entries" }).className;
  expect(look()).toBe("card unfolds");
  const kinds = page().getByRole<HTMLSelectElement>("combobox", { name: "Kind" });
  expect([...kinds.options].map((option) => option.text)).toEqual([
    "All kinds",
    "Decision (0)",
    "Convention (0)",
    "Fact (1)",
    "Warning (0)",
    "Finding (0)",
  ]);
  const narrowed = `${IN_USE}&kind=warning`;
  server.gives.set(narrowed, aPointPage([]));
  fireEvent.change(kinds, { target: { value: "warning" } });
  await settle();
  expect(page().getByText("No entry fits.")).toBeTruthy();
  server.gives.set(`${narrowed}&text=whole+euros`, aPointPage([anEntry(6)]));
  fireEvent.change(page().getByRole("searchbox"), { target: { value: " whole euros " } });
  await settle();
  expect(lines().map((line) => line[1])).toEqual(["point 6"]);
  // What was found can stand at the end of a long text, so no row is cut.
  expect(look()).toBe("card unfolds whole");
  // The filters stay when a person comes back to an empty list.
  server.gives.set(IN_USE, aPointPage([]));
  fireEvent.change(page().getByRole("searchbox"), { target: { value: "" } });
  fireEvent.change(kinds, { target: { value: "all" } });
  await settle();
  expect(page().getByText("No entry is in use.")).toBeTruthy();
  expect(page().getByRole("searchbox")).toBeTruthy();
});

test("an open question is among the kinds as long as the list has one", async () => {
  const asks = anEntry(5, { kind: "question", text: "Who pays at night?" });
  await open([asks]);
  const kinds = page().getByRole<HTMLSelectElement>("combobox", { name: "Kind" });
  const last = () => [...kinds.options].at(-1)?.text;
  expect(last()).toBe("Open question (1)");
  const narrowed = `${IN_USE}&kind=question`;
  server.gives.set(narrowed, aPointPage([asks]));
  fireEvent.change(kinds, { target: { value: "question" } });
  await settle();
  expect(lines().map((line) => line[1])).toEqual(["Who pays at night?"]);
  // Whoever picked it sees what is picked, also when nothing is left.
  server.gives.set(narrowed, aPointPage([]));
  await tell({ what: "memory", project_id: "parking" });
  expect(page().getByText("No entry fits.")).toBeTruthy();
  expect([kinds.value, last()]).toEqual(["question", "Open question (0)"]);
  server.gives.set(IN_USE, aPointPage([anEntry(6)]));
  fireEvent.change(kinds, { target: { value: "all" } });
  await settle();
  expect(last()).toBe("Finding (0)");
});

const WAITING = "/api/waiting/points?project=parking";
const OFFERED = `${POINTS}?state=offered`;

/** A point on which a person decides. */
function forPerson(id: number) {
  const steps = [step("offered", "server", 10)];
  return anEntry(id, { state: "offered", for_person: true, steps });
}

const asOpen = (points: Point[]) => points.map((one) => ({ ...one, entries: [] }));

test("a person decides on the page of the memory", async () => {
  const [first, second, asked] = [forPerson(7), forPerson(8), forPerson(9)];
  const ofCoordinator = { ...forPerson(6), for_person: false };
  const questions = [
    aPointQuestion(asOpen([asked]), { question: "Keep it?" }),
    aPointQuestion(asOpen([second, first])),
  ];
  server.gives.set(WAITING, questions);
  const all = [asked, second, first, ofCoordinator];
  server.gives.set(OFFERED, aPointPage(all));
  await open([anEntry(5)], { by_state: aPointPage(all).by_state });
  expect(page().getByText("3 points wait for your decision, in 2 questions.")).toBeTruthy();
  await press("Decide");
  expect(page().queryByText(/wait for your decision/)).toBeNull();
  const cards = page().getAllByRole("article");
  expect(cards.map((card) => card.getAttribute("aria-label"))).toEqual([
    "A point for the memory",
    "Points for the memory",
  ]);
  // The page belongs to the project. The way begins below it.
  const ways = cards.map((card) =>
    within(card)
      .getAllByRole("link")
      .map((link) => link.textContent),
  );
  expect(ways).toEqual([["thread fees", "Run 2"], ["thread fees"]]);
  // What stands in a card is not listed once more.
  expect(lines().map((line) => line[1])).toEqual(["point 6"]);

  const [card] = cards;
  if (card === undefined) throw new Error("no card");
  fireEvent.click(within(card).getByRole("button", { name: "Take it in" }));
  await settle();
  expect(server.sent.map((one) => one.path)).toEqual(["/api/points/9/decision"]);
  server.gives.set(WAITING, questions.slice(1));
  server.gives.set(OFFERED, aPointPage([second, first, ofCoordinator]));
  await tell({ what: "memory", project_id: "parking" });
  expect(page().getAllByRole("article")).toHaveLength(1);
  expect(page().getByRole("button", { name: "Undo" })).toBeTruthy();
});

test("a card stands under a filter when one of its points fits", async () => {
  server.gives.set(WAITING, [
    aPointQuestion(asOpen([forPerson(9)]), { question: "Keep it?" }),
    aPointQuestion(asOpen([forPerson(8), forPerson(7)])),
  ]);
  server.gives.set(OFFERED, aPointPage([forPerson(9), forPerson(8), forPerson(7)]));
  server.gives.set(`${OFFERED}&text=fee`, aPointPage([forPerson(7)]));
  server.gives.set(`${OFFERED}&text=fees`, aPointPage([]));
  const { by_state } = aPointPage([forPerson(9)]);
  await open([], { by_state });
  await press("Offered 1");
  expect(page().getAllByRole("article")).toHaveLength(2);
  const search = (words: string) => {
    fireEvent.change(page().getByRole("searchbox"), { target: { value: words } });
    return settle();
  };
  await search("fee");
  expect(page().getAllByRole("article")).toHaveLength(1);
  expect(page().getByRole("article", { name: "Points for the memory" })).toBeTruthy();
  expect(rows()).toHaveLength(0);
  await search("fees");
  expect(page().queryByRole("article")).toBeNull();
  expect(page().getByText("No entry fits.")).toBeTruthy();
});

test("an address that names no thread says so and leads to the whole memory", async () => {
  // The server refuses the entries of a thread that is none.
  window.location.hash = entriesFrom("parking", "directory");
  render(<App />);
  await join();
  const line = page().getByText(/^This address names no thread/);
  expect(line.querySelector("a")?.getAttribute("href")).toBe("#/projects/parking/memory");
  expect(page().queryByText(/The server is older than this page/)).toBeNull();
});

test("the address with a thread shows what came from that thread alone", async () => {
  const ofThread = (state: string) => `${POINTS}?state=${state}&thread_id=report`;
  const [asked, other] = [forPerson(9), forPerson(8)];
  const { by_state } = aPointPage([anEntry(5), asked]);
  server.gives.set("/api/threads/report", aThread("report", { title: "Monthly report" }));
  server.gives.set(ofThread("in_use"), aPointPage([anEntry(5)], { by_state }));
  server.gives.set(ofThread("offered"), aPointPage([asked], { by_state }));
  server.gives.set(WAITING, [
    aPointQuestion(asOpen([asked]), { thread_id: "report", thread: "Monthly report" }),
    aPointQuestion(asOpen([other]), { thread_id: "signs", thread: "Signs" }),
  ]);
  window.location.hash = entriesFrom("parking", "report");
  render(<App />);
  await join();
  expect(rows()).toHaveLength(1);
  const line = page().getByText(/^Only what came from the thread/);
  expect(line.textContent).toBe(
    "Only what came from the thread Monthly report. Show the whole memory",
  );
  expect([...line.querySelectorAll("a")].map((one) => one.getAttribute("href"))).toEqual([
    "#/threads/report",
    "#/projects/parking/memory",
  ]);
  // What a person writes would not stand here, and the explanation is for the whole.
  expect(page().queryByRole("button", { name: "Write an entry" })).toBeNull();
  expect(page().queryByText("How the memory works")).toBeNull();
  // What waits from another thread is not counted here and does not stand here.
  expect(page().getByText("One point waits for your decision.")).toBeTruthy();
  await press("Decide");
  expect(page().getAllByRole("article")).toHaveLength(1);
  expect(page().getByText(/^Only what came from the thread/)).toBeTruthy();
});

test("a project where a person decides says so", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { memory: "manual" }));
  server.gives.set(OFFERED, aPointPage([]));
  await open([]);
  expect(page().getByText(/^This project has learned nothing yet/).textContent).toContain(
    "what its agents marked waits for you here.",
  );
  expect(page().getByText(/you take a point into the memory or leave it out/)).toBeTruthy();
  server.gives.set(IN_USE, aPointPage([anEntry(5)]));
  await tell({ what: "memory", project_id: "parking" });
  await press("Offered 0");
  expect(page().getByText(/In this project a person decides on each of them\.$/)).toBeTruthy();
});

/** The line below the list with its button. */
function rest() {
  return page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
}

test("a long list of entries comes in parts", async () => {
  const some = (state: Point["state"], count: number) =>
    Array.from({ length: count }, (_, at) => anEntry(count - at, { state }));
  await open(some("in_use", 57));
  expect(rows()).toHaveLength(20);
  expect(rest()).toBe("20 of 57Show more");
  await press("Show more");
  expect(rest()).toBe("40 of 57Show more");
  await press("Show more");
  expect(rows()).toHaveLength(57);
  expect(rest()).toBeUndefined();
  // Another filter begins anew, also when a person comes back to it.
  server.gives.set(`${POINTS}?state=blocked`, aPointPage(some("blocked", 25)));
  await press(/^Blocked/);
  expect(rest()).toBe("20 of 25Show more");
  await press(/^In use/);
  expect(rest()).toBe("20 of 57Show more");
});

test("what waits for a person takes no room from the other offered points", async () => {
  const asked = [forPerson(50), forPerson(49)];
  const others = Array.from({ length: 30 }, (_, at) => ({
    ...forPerson(48 - at),
    for_person: false,
  }));
  server.gives.set(WAITING, [aPointQuestion(asOpen(asked))]);
  server.gives.set(OFFERED, aPointPage([...asked, ...others]));
  await open([anEntry(5)], { by_state: aPointPage([...asked, ...others]).by_state });
  await press(/^Offered/);
  expect(page().getAllByRole("article")).toHaveLength(1);
  expect(rows()).toHaveLength(20);
  expect(rest()).toBe("20 of 30Show more");
  await press("Show more");
  expect(rows()).toHaveLength(30);
  expect(rest()).toBeUndefined();
});

test("a server that is older than the page is named", async () => {
  server.gives.set("/api/projects/parking", aProject("parking"));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
  expect(page().getByText(/^The server is older than this page/)).toBeTruthy();
});
