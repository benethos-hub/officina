import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point, PointPage, PointStep } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aPoint,
  aPointPage,
  aProject,
  join,
  settle,
  tell,
} from "../live/fakeServer";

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

const ENGINEER = {
  id: "engineer",
  type: "engineer",
  run_id: "run-2",
  place: 2,
  thread_id: "report",
  thread: "Monthly report",
};

function step(
  what: PointStep["what"],
  by: PointStep["by"],
  minute: number,
  changes: Partial<PointStep> = {},
): PointStep {
  return {
    decision: `${what} at ${String(minute)}`,
    what,
    by,
    agent: null,
    run_id: null,
    reason: "",
    words_before: null,
    time: `2026-01-02T03:${String(minute).padStart(2, "0")}:00Z`,
    ...changes,
  };
}

/** A point that a thread offered to the project and that the coordinator took in. */
function anEntry(id: number, changes: Partial<Point> = {}): Point {
  return aPoint(id, {
    level: "project",
    thread_id: "report",
    agent: null,
    found_by: ENGINEER,
    made_from: id - 1,
    steps: [step("offered", "server", 10), step("put_to_use", "coordinator", 12)],
    ...changes,
  });
}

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

/** What each row says before it is opened: its kind, its words and the line below. */
function lines() {
  return rows().map((row) => [
    row.querySelector("summary .name")?.textContent,
    ...[...(row.querySelector("summary .text")?.childNodes ?? [])].map(
      (part) => part.textContent,
    ),
  ]);
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

test("a memory that holds nothing says how something gets there", async () => {
  await open([]);
  const tab = page().getByRole("link", { name: "Memory" });
  expect(tab.getAttribute("aria-current")).toBe("page");
  expect(document.title).toBe("Memory of parking - agent-xt");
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
  await open([
    anEntry(9, { kind: "warning", text: "Give the column a format." }),
    anEntry(8, { work_missing: "not_in" }),
    anEntry(7, { work_missing: "given_up" }),
    anEntry(6, { steps: [step("handed_on", "server", 10)] }),
    anEntry(5, { found_by: null, made_from: null, steps: [step("written", "person", 10)] }),
  ]);
  const [first, ...others] = lines();
  expect(first?.slice(0, 2)).toEqual(["Warning", "Give the column a format."]);
  expect(first?.[2]).toMatch(/^From the thread Monthly report, .*\d$/);
  const [missing, givenUp, ofConsole, ofPerson] = others.map((line) => line[2]);
  expect(missing).toMatch(/^From the thread Monthly report, .*Its result is not brought in yet\.$/);
  expect(givenUp).toMatch(/It was given up, so its work is not part of the project\.$/);
  expect(ofConsole).toMatch(/^From the console, /);
  expect(ofPerson).toMatch(/^Written by a person, /);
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
  const kinds = page().getByRole<HTMLSelectElement>("combobox", { name: "Kind" });
  expect([...kinds.options].map((option) => option.text)).toEqual([
    "All kinds",
    "Decision (0)",
    "Convention (0)",
    "Fact (1)",
    "Warning (0)",
    "Open question (0)",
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
  // The filters stay when a person comes back to an empty list.
  server.gives.set(IN_USE, aPointPage([]));
  fireEvent.change(page().getByRole("searchbox"), { target: { value: "" } });
  fireEvent.change(kinds, { target: { value: "all" } });
  await settle();
  expect(page().getByText("No entry is in use.")).toBeTruthy();
  expect(page().getByRole("searchbox")).toBeTruthy();
});

test("older entries stand behind a button", async () => {
  await open([anEntry(9), anEntry(7)], { older: true });
  server.gives.set(`${IN_USE}&after=7`, aPointPage([anEntry(5)]));
  await press("Show older ones");
  expect(lines().map((line) => line[1])).toEqual(["point 9", "point 7", "point 5"]);
  expect(page().queryByRole("button", { name: "Show older ones" })).toBeNull();
});

test("a server that is older than the page is named", async () => {
  server.gives.set("/api/projects/parking", aProject("parking"));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
  expect(page().getByText(/^The server is older than this page/)).toBeTruthy();
});
