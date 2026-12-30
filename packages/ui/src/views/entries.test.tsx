import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point, PointPage, Project } from "../api/types";
import { App } from "../App";
import { FakeServer, aPointPage, aProject, join, settle, tell } from "../live/fakeServer";
import { anEntry, step } from "./fakeEntries";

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

/** Give a page of the points in one state, and that of the pinned ones among them. */
function give(points: Point[], changes: Partial<PointPage> = {}) {
  const state = points[0]?.state ?? "in_use";
  const pinned = points.filter((one) => one.pinned);
  const pinned_characters = pinned.reduce((sum, one) => sum + (one.characters ?? 0), 0);
  const both = { pinned_characters, ...changes };
  server.gives.set(`${POINTS}?state=${state}`, aPointPage(points, both));
  server.gives.set(`${POINTS}?state=${state}&pinned=true`, aPointPage(pinned, both));
  for (const one of points) {
    server.gives.set(`/api/points/${String(one.id)}`, { ...one, originals: [] });
  }
}

/** The page of the memory with these entries. */
async function open(points: Point[], project: Partial<Project> = {}) {
  server.gives.set("/api/projects/parking", aProject("parking", project));
  give(points);
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
}

/** The server did it, and the memory changed with it. */
async function goesOn(points: Point[], changes?: Partial<PointPage>) {
  give(points, changes);
  await tell({ what: "memory", project_id: "parking" });
}

function page() {
  return within(screen.getByRole("main"));
}

/** The words of each entry in a list. */
function wordsIn(name: string) {
  const list = page().queryByRole("list", { name });
  return [...(list?.querySelectorAll("summary .text") ?? [])].map(
    (text) => text.firstChild?.textContent,
  );
}

/** Open the row of an entry. */
async function unfold(text: string) {
  const row = page().getByText(text).closest("details");
  if (row === null) throw new Error("no row");
  row.open = true;
  fireEvent(row, new Event("toggle"));
  await settle();
  return within(row);
}

async function press(name: string, where: { getByRole: typeof screen.getByRole } = page()) {
  fireEvent.click(where.getByRole("button", { name }));
  await settle();
}

function button(name: string) {
  return page().getByRole<HTMLButtonElement>("button", { name });
}

/** Fill a field of the form that is open. */
function fill(label: string, value: string) {
  const form = within(page().getByRole("form"));
  fireEvent.change(form.getByLabelText(label), { target: { value } });
}

/** What was sent since the last call. */
function sent() {
  return server.sent.splice(0).map(({ method, path, body }) => [`${method} ${path}`, body]);
}

/** The line that says what a person did last. */
function lastAct() {
  const line = page().getByRole("button", { name: "Close" }).parentElement;
  if (line === null) throw new Error("no line");
  return line;
}

function said() {
  return lastAct().querySelector("p")?.textContent;
}

test("the pinned entries stand first, with what they take of their limit", async () => {
  await open([
    anEntry(9, { characters: 90 }),
    anEntry(7, { pinned: true, characters: 1250 }),
    anEntry(5, { pinned: true, characters: 150 }),
  ]);
  expect(wordsIn("Pinned entries")).toEqual(["point 7", "point 5"]);
  expect(wordsIn("Entries")).toEqual(["point 9"]);
  const meter = page().getByRole("meter", { name: "Used by the pinned entries" });
  expect([meter.ariaValueNow, meter.ariaValueMax]).toEqual(["1400", "4000"]);
  const [first] = page().getAllByText(/characters$/, { selector: ".mark" });
  expect(first?.textContent).toBe(`${(1250).toLocaleString()} characters`);
  // Nothing is asked for that is not there.
  server.asked.length = 0;
  await goesOn([anEntry(9)]);
  expect(server.asked.filter((path) => path.includes("pinned"))).toHaveLength(1);
  server.asked.length = 0;
  await goesOn([anEntry(9), anEntry(8)]);
  expect(server.asked.filter((path) => path.includes("pinned"))).toHaveLength(0);
  expect(page().queryByRole("meter")).toBeNull();
  expect(wordsIn("Entries")).toEqual(["point 9", "point 8"]);
});

test("a person pins an entry and takes the pin off", async () => {
  await open([anEntry(7, { characters: 90 })]);
  await unfold("point 7");
  await press("Pin it");
  expect(sent()).toEqual([["PATCH /api/points/7", { pinned: true }]]);
  // Nothing is done twice while the entry is still there as it was.
  expect(button("Block").disabled).toBe(true);
  const pinned = step("pinned", "person", 14);
  await goesOn([anEntry(7, { pinned: true, characters: 90, steps: [pinned] })]);
  expect(said()).toBe("It goes along with every task now. Fact: point 7");
  expect(wordsIn("Pinned entries")).toEqual(["point 7"]);
  await unfold("point 7");
  await press("Take the pin off");
  expect(sent()).toEqual([["PATCH /api/points/7", { pinned: false }]]);
  await goesOn([anEntry(7, { characters: 90 })]);
  expect(said()).toBe("It no longer goes along with every task. Fact: point 7");
});

test("an entry is not pinned when there is no room for it", async () => {
  const others = anEntry(5, { pinned: true, characters: 3900 });
  await open([anEntry(7, { characters: 120 }), others]);
  await unfold("point 7");
  expect(button("Pin it").disabled).toBe(true);
  const hint = "It has 120 characters. Only 100 are free among the pinned entries.";
  expect(page().getByText(hint)).toBeTruthy();
  await goesOn([anEntry(7, { characters: 100 }), others]);
  expect(button("Pin it").disabled).toBe(false);
  expect(page().queryByText(/are free among/)).toBeNull();
  // Somebody else pinned one meanwhile.
  const detail = "The pinned entries would have 4100 characters. They may have 4000.";
  server.answers.set("/api/points/7", { status: 409, body: { detail } });
  await press("Pin it");
  expect(page().getByRole("alert").textContent).toBe(detail);
});

test("a person changes the words of an entry", async () => {
  const entry = anEntry(7, { reason: "It was off by a cent.", pinned: true, characters: 90 });
  await open([entry]);
  await unfold("point 7");
  await press("Change");
  const form = page().getByRole("form", { name: "Change the entry" });
  expect(form.contains(document.activeElement)).toBe(true);
  expect(page().getByText(/^It is pinned\. All pinned entries together take 90 of/)).toBeTruthy();
  // As it is there is nothing to keep.
  expect(button("Keep the words").disabled).toBe(true);
  fill("What the agents should know", " point 7 ");
  expect(button("Keep the words").disabled).toBe(true);
  fill("What the agents should know", "Round at the end.");
  const detail = "The pinned entries would have 4100 characters. They may have 4000.";
  server.answers.set("/api/points/7", { status: 409, body: { detail } });
  await press("Keep the words");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete("/api/points/7");
  sent();
  await press("Keep the words");
  const words = { kind: "fact", text: "Round at the end.", reason: "It was off by a cent." };
  expect(sent()).toEqual([["PATCH /api/points/7", words]]);
  expect(said()).toBe("Changed. Fact: Round at the end.");
  expect(page().queryByRole("form")).toBeNull();
  await press("Undo", within(lastAct()));
  expect(sent()).toEqual([["POST /api/points/7/undo", {}]]);
});

test("a person blocks an entry and takes the block off", async () => {
  await open([anEntry(7)]);
  await unfold("point 7");
  await press("Block");
  expect(sent()).toEqual([["POST /api/points/7/block", {}]]);
  expect(said()).toBe("Blocked. No agent reads it any more. Fact: point 7");
  const steps = [step("put_to_use", "coordinator", 12), step("blocked", "person", 14)];
  give([anEntry(7, { state: "blocked", steps })]);
  await goesOn([], { by_state: aPointPage([anEntry(7, { state: "blocked" })]).by_state });
  await press("Blocked 1");
  await unfold("point 7");
  await press("Take the block off");
  expect(sent()).toEqual([["POST /api/points/7/undo", {}]]);
  expect(said()).toBe("The block is taken off. Fact: point 7");
  // For that there is no way back.
  expect(page().queryByRole("button", { name: "Undo" })).toBeNull();
});

test("an entry that is out of date is used again", async () => {
  const state = "out_of_date";
  const steps = [step("replaced", "coordinator", 12)];
  give([
    anEntry(7, { state, steps, replaced_by: 9 }),
    anEntry(6, { state, steps: [step("out_of_date", "coordinator", 12)] }),
  ]);
  await open([anEntry(9)]);
  await press("Out of date 0");
  await unfold("point 7");
  expect(button("Use it again").getAttribute("aria-describedby")).toBeTruthy();
  expect(page().getByText(/^It takes its place back\. The one that has it now/)).toBeTruthy();
  await press("Use it again");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: false }]]);
  expect(said()).toBe("In use again. Fact: point 7");
  await tell({ what: "memory", project_id: "parking" });
  fireEvent.click(page().getByLabelText("The one that took its place holds too"));
  expect(page().getByText(/can look both up then\.$/)).toBeTruthy();
  await press("Use it again");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: true }]]);
  // Nothing has the place of the other one.
  const other = await unfold("point 6");
  expect(other.queryByRole("checkbox")).toBeNull();
  expect(other.getByText(/can look it up then\.$/)).toBeTruthy();
});

test("a person decides again on what was left out", async () => {
  const state = "left_out";
  give([
    anEntry(7, { state, steps: [step("left_out", "coordinator", 12)] }),
    // An entry that a person wrote is left out when that is taken back.
    anEntry(6, { state, steps: [step("written", "person", 12), step("undone", "person", 13)] }),
  ]);
  await open([anEntry(9)]);
  await press("Left out 0");
  const row = await unfold("point 7");
  expect(row.getByText(/with every other point that the same decision left out\.$/)).toBeTruthy();
  await press("Decide on it again");
  expect(sent()).toEqual([["POST /api/points/7/undo", {}]]);
  expect(said()).toBe("Offered again. It waits for your decision. Fact: point 7");
  const other = await unfold("point 6");
  expect(other.queryAllByRole("button")).toHaveLength(0);
});

test("the newest decision on an entry can be taken back in its story", async () => {
  const taken = step("put_to_use", "coordinator", 12);
  await open([anEntry(7, { steps: [step("offered", "server", 10), taken] })]);
  const row = await unfold("point 7");
  await press("Undo", row);
  expect(sent()).toEqual([["POST /api/points/7/undo", {}]]);
  expect(said()).toBe("The decision is taken back.");
  const undo = () => row.queryAllByRole("button", { name: "Undo" });
  // A decision is taken back once.
  await goesOn([anEntry(7, { steps: [taken, step("undone", "person", 14)] })]);
  expect(undo()).toHaveLength(0);
  // A removed original stays removed. The decision before that can be taken back.
  await goesOn([anEntry(7, { steps: [taken, step("original_removed", "person", 14)] })]);
  expect(undo()).toHaveLength(1);
  expect(undo()[0]?.closest("li")?.textContent).toMatch(/^The coordinator took it into/);
  // What the server did follows from the thread.
  await goesOn([anEntry(7, { steps: [taken, step("put_to_use", "server", 14)] })]);
  expect(undo()).toHaveLength(0);
});

test("a person writes an entry", async () => {
  server.answers.set(POINTS, { status: 201, body: anEntry(12) });
  await open([anEntry(7, { pinned: true, characters: 90 })]);
  await press("Write an entry");
  const form = page().getByRole("form", { name: "A new entry" });
  expect(form.contains(document.activeElement)).toBe(true);
  expect(button("Write the entry").disabled).toBe(true);
  fill("Kind", "convention");
  expect(within(form).getByText("How things are done in this project.")).toBeTruthy();
  fill("What the agents should know", "Round at the end. ");
  fill("Why it matters", "It was off by a cent.");
  fireEvent.click(page().getByLabelText("It goes along with every task"));
  await press("Write the entry");
  const words = { kind: "convention", text: "Round at the end.", reason: "It was off by a cent." };
  expect(sent()).toEqual([[`POST ${POINTS}`, { ...words, pinned: true }]]);
  expect(page().queryByRole("form")).toBeNull();
  expect(said()).toBe("Written. Convention: Round at the end.");
  await press("Undo");
  expect(sent()).toEqual([["POST /api/points/12/undo", {}]]);
  // The main button opens the form and closes it.
  await press("Write an entry");
  expect(button("Write an entry").getAttribute("aria-expanded")).toBe("true");
  await press("Write an entry");
  expect(page().queryByRole("form")).toBeNull();
});

test("a new entry is not pinned when the pinned ones take all the room", async () => {
  await open([anEntry(7, { pinned: true, characters: 4000 })]);
  await press("Write an entry");
  const pin = page().getByLabelText<HTMLInputElement>("It goes along with every task");
  expect(pin.disabled).toBe(true);
  expect(page().getByRole("form").textContent).toContain("Pinned entries together take 4");
});

test("the words of an entry go into the instructions", async () => {
  await open([anEntry(7)], { instructions: "Speak German." });
  await unfold("point 7");
  await press("Add to the instructions");
  expect(window.location.hash).toBe("#/projects/parking/settings");
  const field = page().getByRole<HTMLTextAreaElement>("textbox", { name: "Instructions" });
  expect(field.value).toBe("Speak German.\n\npoint 7");
  // It is offered once. Nothing was sent so far.
  await press("Cancel");
  expect(server.sent).toHaveLength(0);
  window.location.hash = "#/projects/parking/memory";
  await settle();
  window.location.hash = "#/projects/parking/settings";
  await settle();
  expect(page().getByText("Speak German.")).toBeTruthy();
  expect(page().queryByRole("textbox")).toBeNull();
});

test.each([
  ["in the archive", { archived_at: "2026-01-02T03:04:05Z" }],
  ["on a server of an earlier version", { pinned_size: undefined }],
])("nobody changes the memory of a project %s", async (_, changes) => {
  await open([anEntry(7)], changes);
  const row = await unfold("point 7");
  expect(row.getByText("Number")).toBeTruthy();
  expect(row.queryAllByRole("button")).toHaveLength(0);
  expect(page().queryByRole("button", { name: "Write an entry" })).toBeNull();
  expect(page().queryByText(/You can change all of it/)).toBeNull();
});
