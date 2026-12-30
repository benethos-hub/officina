import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point, Project } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aPoint,
  aPointPage,
  aPointQuestion,
  aProject,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { entryAddress } from "./address";
import { ENGINEER, anEntry, step } from "./fakeEntries";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set(
    "/api/projects/parking/points?pinned=true&most=1",
    aPointPage([], { pinned_characters: 100 }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function give(entry: Point) {
  server.gives.set(`/api/points/${String(entry.id)}`, { ...entry, originals: [], entries: [] });
}

/** The page of an entry. */
async function open(entry: Point, project: Partial<Project> = {}) {
  server.gives.set("/api/projects", [aProject("parking", project)]);
  server.gives.set("/api/projects/parking", aProject("parking", project));
  give(entry);
  window.location.hash = entryAddress("parking", 12);
  render(<App />);
  await join();
}

async function changes(entry: Point) {
  give(entry);
  await tell({ what: "memory", project_id: "parking" });
}

function page() {
  return within(screen.getByRole("main"));
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

const title = () => page().getByRole("heading", { level: 1 }).textContent;
const chip = () => page().getByRole("banner").querySelector(".chip")?.textContent;
const means = () => page().getByRole("region", { name: "The entry" }).firstChild?.textContent;

test("a link to an entry shows it alone, with everything about it", async () => {
  await open(anEntry(12, { reason: "The law says so.", characters: 40 }));
  expect(title()).toBe("Entry 12");
  expect(document.title).toBe("Entry 12 of parking - agent-xt");
  expect(chip()).toBe("in use");
  expect(means()).toMatch(/^The agents of every thread can look it up\./);
  // The row is open, and no list stands around it.
  expect(page().getByText("point 12").closest("details")?.open).toBe(true);
  expect(page().getByText("The law says so.")).toBeTruthy();
  expect(page().getByRole("button", { name: "Pin it" })).toBeTruthy();
  expect(page().queryByRole("searchbox")).toBeNull();
  const path = page().getByRole("navigation", { name: "Path" });
  expect([...path.querySelectorAll("a")].map((one) => one.getAttribute("href"))).toEqual([
    "#/overview",
    "#/projects/parking",
    "#/projects/parking/memory",
  ]);
  const bar = within(screen.getByRole("navigation", { name: "Pages" }));
  expect(bar.getByRole("link", { name: "Context" }).getAttribute("aria-current")).toBe("page");
});

test("an entry leads to the point of the agent as long as the archive holds it", async () => {
  const ofThread = aPoint(11, { level: "thread", thread_id: "report", made_from: 10 });
  const ofAgent = aPoint(10, { level: "agent", agent: ENGINEER });
  const run = () => page().getByRole("link", { name: "run 2" });
  const showing = async (entry: Point, originals: Point[]) => {
    server.gives.set("/api/points/12", { ...entry, originals, entries: [] });
    await tell({ what: "memory", project_id: "parking" });
  };
  await open(anEntry(12));
  await showing(anEntry(12), [ofThread, ofAgent]);
  expect(run().getAttribute("href")).toBe("#/runs/run-2/10");
  const said = "(its original was removed from the archive)";
  expect(page().queryByText(said)).toBeNull();
  // The point of the thread is none of the run.
  await showing(anEntry(12), [{ ...ofThread, original_removed: true }]);
  expect(run().getAttribute("href")).toBe("#/runs/run-2");
  expect(page().getByText(said)).toBeTruthy();
  await showing(anEntry(12, { original_removed: true }), []);
  expect(run().getAttribute("href")).toBe("#/runs/run-2");
  expect(page().getByText(said)).toBeTruthy();
});

test("an entry stays on its page whatever a person does with it", async () => {
  await open(anEntry(12));
  await press("Block");
  expect(server.sent).toEqual([{ method: "POST", path: "/api/points/12/block", body: {} }]);
  const blocked = step("blocked", "person", 20);
  await changes(anEntry(12, { state: "blocked", steps: [blocked] }));
  expect(chip()).toBe("blocked");
  expect(means()).toMatch(/^It was taken away from the agents\./);
  expect(page().getByRole("button", { name: "Take the block off" })).toBeTruthy();
  // It is said once more for a screen reader.
  expect(page().getAllByText(/^Blocked\. No agent reads it any more\./)).toHaveLength(2);
});

test("a point that waits for a person stands there as the question", async () => {
  const offered = { state: "offered", for_person: true, question: "Does it hold?" } as const;
  const asked = anEntry(12, offered);
  server.gives.set("/api/waiting/points?project=parking", [
    aPointQuestion([{ ...anEntry(3), entries: [] }]),
    aPointQuestion([{ ...asked, entries: [] }], { question: "Does it hold?" }),
  ]);
  await open(asked);
  expect(title()).toBe("Point 12");
  expect(chip()).toBe("asks you");
  expect(page().getAllByRole("article")).toHaveLength(1);
  await press("Take it in");
  server.gives.set("/api/waiting/points?project=parking", []);
  await changes(anEntry(12));
  expect(title()).toBe("Entry 12");
  expect(chip()).toBe("in use");
  expect(page().queryByRole("article")).toBeNull();
  expect(page().getByText("point 12")).toBeTruthy();
});

test.each<[string, Partial<Point>, string]>([
  ["Entry 12", { pinned: true, characters: 40 }, "It goes along with every task."],
  ["Point 12", { state: "offered" }, "Nobody has decided on it yet."],
  ["Point 12", { state: "left_out" }, "It was left out. Its own thread alone keeps it."],
  ["Point 12", { state: "left_out", found_by: null }, "It was left out. No agent reads it."],
  ["Entry 12", { state: "out_of_date" }, "It does not hold any more. No agent reads it."],
])("the page of %s says what %o means", async (name, state, words) => {
  await open(anEntry(12, state));
  expect(title()).toBe(name);
  expect(means()).toContain(words);
});

test("nothing waits in an archived project", async () => {
  await open(anEntry(12, { state: "offered", for_person: true }), {
    archived_at: "2026-01-02T03:04:05Z",
  });
  expect(chip()).toBe("offered");
  expect(means()).toBe("Nobody has decided on it.");
  expect(page().queryAllByRole("button")).toHaveLength(0);
});

test.each<[string, Point | null]>([
  ["is of a thread", aPoint(12, { level: "thread" })],
  ["is of another project", anEntry(12, { project_id: "trains" })],
  ["does not exist", null],
])("a number that %s is no entry of the memory", async (_, point) => {
  await open(point ?? anEntry(13));
  expect(title()).toBe("Entry 12");
  expect(chip()).toBeUndefined();
  expect(means()).toBe("The memory of this project has no entry with this number.");
});
