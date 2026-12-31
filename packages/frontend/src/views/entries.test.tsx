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

/** Give the points in one state, and those with and without a pin among them. */
function give(points: Point[], changes: Partial<PointPage> = {}) {
  const state = points[0]?.state ?? "in_use";
  const pinned = points.filter((one) => one.pinned);
  const pinned_characters = pinned.reduce((sum, one) => sum + (one.characters ?? 0), 0);
  const both = { pinned_characters, ...changes };
  server.gives.set(`${POINTS}?state=${state}`, aPointPage(points, both));
  server.gives.set(`${POINTS}?state=${state}&pinned=true`, aPointPage(pinned, both));
  const others = points.filter((one) => !one.pinned);
  server.gives.set(`${POINTS}?state=${state}&pinned=false`, aPointPage(others, both));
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
  // Both parts are asked for while a pin is there, and none of them without one.
  server.asked.length = 0;
  await goesOn([anEntry(9)]);
  expect(server.asked.filter((path) => path.includes("pinned"))).toHaveLength(2);
  server.asked.length = 0;
  await goesOn([anEntry(9), anEntry(8)]);
  expect(server.asked.filter((path) => path.includes("pinned"))).toHaveLength(0);
  expect(page().queryByRole("meter")).toBeNull();
  expect(wordsIn("Entries")).toEqual(["point 9", "point 8"]);
});

test("each of the two parts comes by itself when it is long", async () => {
  const some = (from: number, to: number, changes: Partial<Point>) =>
    Array.from({ length: from - to + 1 }, (_, at) => anEntry(from - at, changes));
  const pinned = some(90, 61, { pinned: true, characters: 50 });
  await open([...pinned, ...some(45, 1, {})]);
  const lines = () =>
    page()
      .queryAllByRole("button", { name: "Show more" })
      .map((one) => one.parentElement?.firstChild?.textContent);
  /** The line below a list with its button. */
  const line = (name: string) =>
    page().getByRole("list", { name }).nextElementSibling?.textContent;
  expect(lines()).toHaveLength(2);
  expect(line("Pinned entries")).toBe("20 of 30Show more");
  expect(line("Entries")).toBe("20 of 45Show more");
  // The pinned ones take no room from the others.
  expect(wordsIn("Entries")).toEqual(some(45, 26, {}).map(({ text }) => text));
  const rest = page().getByRole("list", { name: "Entries" }).nextElementSibling as HTMLElement;
  await press("Show more", within(rest));
  expect(wordsIn("Entries")).toHaveLength(40);
  expect(wordsIn("Pinned entries")).toHaveLength(20);
  // A new entry takes none of them away.
  await goesOn([...pinned, ...some(46, 1, {})]);
  expect(line("Entries")).toBe("41 of 46Show more");
  expect(line("Pinned entries")).toBe("20 of 30Show more");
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
  fill("When an agent needs it", "Read before you add up fees. ");
  expect(button("Keep the words").disabled).toBe(false);
  fill("What the agents should know", "Round at the end.");
  const detail = "The pinned entries would have 4100 characters. They may have 4000.";
  server.answers.set("/api/points/7", { status: 409, body: { detail } });
  await press("Keep the words");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete("/api/points/7");
  sent();
  await press("Keep the words");
  const words = {
    kind: "fact",
    text: "Round at the end.",
    line: "Read before you add up fees.",
    reason: "It was off by a cent.",
  };
  expect(sent()).toEqual([["PATCH /api/points/7", words]]);
  expect(said()).toBe("Changed. Fact: Round at the end.");
  expect(page().queryByRole("form")).toBeNull();
  await press("Undo", within(lastAct()));
  expect(sent()).toEqual([["POST /api/points/7/undo", {}]]);
});

test("an entry keeps a kind that no form offers any more", async () => {
  await open([anEntry(7, { kind: "question" })]);
  await unfold("point 7");
  await press("Change");
  const form = within(page().getByRole("form", { name: "Change the entry" }));
  const kind = form.getByLabelText<HTMLSelectElement>("Kind");
  expect(kind.value).toBe("question");
  fireEvent.change(kind, { target: { value: "fact" } });
  fireEvent.change(kind, { target: { value: "question" } });
  fill("What the agents should know", "Who pays at night?");
  sent();
  await press("Keep the words");
  const words = { kind: "question", text: "Who pays at night?", line: "", reason: "" };
  expect(sent()).toEqual([["PATCH /api/points/7", words]]);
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

/** An entry with the ones that lose their place when a person puts it to use. */
function against(entry: Point, ...entries: Point[]) {
  give([entry]);
  const whole = { ...entry, originals: [], entries };
  server.gives.set(`/api/points/${String(entry.id)}`, whole);
}

const OUT_OF_DATE: Partial<Point> = {
  state: "out_of_date",
  steps: [step("replaced", "coordinator", 12)],
};

test("an entry that is out of date takes its place back", async () => {
  const newer = anEntry(9, { text: "The fee is rounded down.", pinned: true });
  against(anEntry(7, { ...OUT_OF_DATE, replaced_by: 9 }), newer);
  await open([newer]);
  await press("Out of date 0");
  const row = await unfold("point 7");
  // A person knows what goes before they decide.
  const goes = row.getByText("This one has its place now:").parentElement;
  expect(goes?.textContent).toContain("FactThe fee is rounded down.");
  // It is not named a second time above.
  expect(row.queryByText("In its place")).toBeNull();
  const hint = "That one is out of date then. It gets the pin when it fits.";
  expect(row.getByText(hint)).toBeTruthy();
  await press("Use it again");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: false }]]);
  expect(said()).toBe("In use again. Fact: point 7");
  // It is loaded once more and still there. Now both hold.
  await tell({ what: "memory", project_id: "parking" });
  fireEvent.click(row.getByRole("checkbox", { name: "That one holds too" }));
  expect(row.getByText("Both are in the memory then.")).toBeTruthy();
  await press("Use it again");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: true }]]);
});

test("an offer that its thread put in its place goes too", async () => {
  const offer = anEntry(9, { text: "The fee is rounded down.", state: "offered" });
  against(anEntry(7, OUT_OF_DATE), offer);
  await open([anEntry(3)]);
  await press("Out of date 0");
  const row = await unfold("point 7");
  const words = "It would take the place of this one. Nobody has decided on that yet:";
  const goes = row.getByText(words).parentElement;
  expect(goes?.textContent).toMatch(/FactThe fee is rounded down\..*offered$/);
  expect(row.queryByText("This one has its place now:")).toBeNull();
  expect(row.getByText("That one is out of date then.")).toBeTruthy();
  await press("Use it again");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: false }]]);

  // Another entry can have its place in the project at the same time.
  against(anEntry(7, { ...OUT_OF_DATE, replaced_by: 5 }), anEntry(5), offer);
  await tell({ what: "memory", project_id: "parking" });
  expect(row.getByText("This one has its place now:").parentElement?.textContent).toContain(
    "point 5",
  );
  expect(row.getByText(/^It would also take the place of this one\./)).toBeTruthy();
  expect(row.getByText("Those are out of date then.")).toBeTruthy();
  // An offer does not hold. It only stays what it is.
  fireEvent.click(row.getByRole("checkbox", { name: "Leave those as they are" }));
  expect(row.getByText("The agents of every thread can look it up then.")).toBeTruthy();
  await press("Use it again");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: true }]]);
});

test("a person takes in a single point that was left out", async () => {
  const entry = anEntry(7, { state: "left_out", steps: [step("left_out", "coordinator", 12)] });
  const blocked = anEntry(3, { text: "Every page is in German.", state: "blocked" });
  against(entry, blocked);
  await open([anEntry(9)]);
  await press("Left out 0");
  const row = await unfold("point 7");
  const goes = row.getByText("It speaks against this. No entry loses its place.");
  expect(goes.parentElement?.textContent).toMatch(/Every page is in German\..*blocked$/);
  expect(row.queryByRole("checkbox")).toBeNull();
  await press("Take it in");
  expect(sent()).toEqual([["POST /api/points/7/use-again", { both_hold: false }]]);
  expect(said()).toBe("Taken in. Fact: point 7");
});

test("a person decides before the coordinator does", async () => {
  const entry = anEntry(7, { state: "offered", steps: [step("offered", "server", 10)] });
  const [first, second] = [anEntry(3), anEntry(4)];
  against(entry, first, second);
  await open([first]);
  await press("Offered 0");
  const row = await unfold("point 7");
  expect(row.getByText("It would take the place of:")).toBeTruthy();
  expect(row.getByText("Those are out of date then.")).toBeTruthy();
  expect(row.getByText("Its own thread alone keeps it.")).toBeTruthy();
  fireEvent.click(row.getByRole("checkbox", { name: "Those hold too" }));
  expect(row.getByText("All of them are in the memory then.")).toBeTruthy();
  fireEvent.click(row.getByRole("checkbox", { name: "Those hold too" }));
  await press("Take it in");
  const path = "POST /api/points/7/decision";
  expect(sent()).toEqual([[path, { answer: "take", both_hold: false }]]);
  await tell({ what: "memory", project_id: "parking" });
  await press("Leave it out");
  expect(sent()).toEqual([[path, { answer: "leave" }]]);
  expect(said()).toBe("Left out. Fact: point 7");
  await tell({ what: "memory", project_id: "parking" });
  await press("I write the entry myself");
  expect(row.getByText(/as you write it, and takes the place of those\.$/)).toBeTruthy();
  fill("What the agents should know", "Round at the end.");
  await press("Write the entry");
  const words = { kind: "fact", text: "Round at the end.", line: "", reason: "" };
  expect(sent()).toEqual([[path, { answer: "take", ...words, both_hold: false }]]);
  expect(said()).toBe("Written. Fact: Round at the end.");
});

test("nothing is put to use before the page knows what goes", async () => {
  const entry = anEntry(7, { ...OUT_OF_DATE, replaced_by: 9 });
  against(entry);
  server.gives.delete("/api/points/7");
  await open([anEntry(9)]);
  await press("Out of date 0");
  await unfold("point 7");
  expect(button("Use it again").disabled).toBe(true);
  against(entry);
  await tell({ what: "memory", project_id: "parking" });
  expect(button("Use it again").disabled).toBe(false);
  expect(page().getByText(/No entry loses its place\.$/)).toBeTruthy();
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
  fill("When an agent needs it", " Read before you add up fees.");
  fill("Why it matters", "It was off by a cent.");
  fireEvent.click(page().getByLabelText("It goes along with every task"));
  await press("Write the entry");
  const words = {
    kind: "convention",
    text: "Round at the end.",
    line: "Read before you add up fees.",
    reason: "It was off by a cent.",
  };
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
  expect(window.location.hash).toBe("#/projects/parking/instructions");
  const field = page().getByRole<HTMLTextAreaElement>("textbox", { name: "Instructions" });
  expect(field.value).toBe("Speak German.\n\npoint 7");
  // A long text would hide what is new, so its end is in sight.
  expect(field.selectionStart).toBe(field.value.length);
  const BROUGHT = /The words of the entry stand at the end\. The entry stays in the memory/;
  expect(page().getByText(BROUGHT)).toBeTruthy();
  // It is offered once. Nothing was sent so far.
  await press("Cancel");
  expect(server.sent).toHaveLength(0);
  await press("Edit");
  expect(page().queryByText(BROUGHT)).toBeNull();
  await press("Cancel");
  window.location.hash = "#/projects/parking/memory";
  await settle();
  window.location.hash = "#/projects/parking/instructions";
  await settle();
  expect(page().getByText("Speak German.")).toBeTruthy();
  expect(page().queryByRole("textbox")).toBeNull();
});

test.each([
  ["in the archive", { archived_at: "2026-01-02T03:04:05Z" }],
  ["on a server of an earlier version", { pinned_size: undefined }],
])("nobody changes the memory of a project %s", async (_, changes) => {
  const entry = anEntry(7);
  delete entry.took_place_of;
  await open([entry], changes);
  const row = await unfold("point 7");
  expect(row.getByText("Number")).toBeTruthy();
  expect(row.queryAllByRole("button")).toHaveLength(0);
  expect(page().queryByRole("button", { name: "Write an entry" })).toBeNull();
  expect(page().queryByText(/You can change all of it/)).toBeNull();
});
