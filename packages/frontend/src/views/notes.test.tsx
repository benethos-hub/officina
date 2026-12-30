import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point, Project } from "../api/types";
import { App } from "../App";
import { FakeServer, aPoint, aPointPage, aProject, join, settle, tell } from "../live/fakeServer";
import { entryAddress, notesAddress } from "./address";
import { aNote, anEntry, step } from "./fakeEntries";

const NOTES = "/api/projects/parking/notes";
const IN_USE = "/api/projects/parking/points?state=in_use";
const GOALS = aNote(57, "Goals\nCount the cars.\nCount the bikes.");
const RATES = aNote(58, "The rates are in euros.", {
  found_by: null,
  steps: [step("written", "person", 20)],
});

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set(IN_USE, aPointPage([anEntry(5)]));
  server.gives.set("/api/projects/parking/points?pinned=true&most=1", aPointPage([]));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function give(...notes: Point[]) {
  server.gives.set(NOTES, notes);
}

function giveOne(note: Point) {
  server.gives.set(`/api/points/${String(note.id)}`, { ...note, originals: [], entries: [] });
}

async function open(address = "#/projects/parking/memory") {
  window.location.hash = address;
  render(<App />);
  await join();
}

const changed = () => tell({ what: "memory", project_id: "parking" });

function page() {
  return within(screen.getByRole("main"));
}

function part() {
  return within(page().getByRole("region", { name: "Notes of the coordinator" }));
}

function rows() {
  const list = part().queryByRole("list", { name: "Notes of the coordinator" });
  return [...(list?.querySelectorAll<HTMLDetailsElement>("details.unfold") ?? [])];
}

/** What a row says as long as it is closed, without the time. */
function lines() {
  return rows().map((row) =>
    [...(row.querySelector("summary .text")?.childNodes ?? [])].map((one) =>
      one.textContent?.replace(/, \d.*$/, ""),
    ),
  );
}

async function openRow(index = 0) {
  const row = rows()[index];
  if (row === undefined) throw new Error("There is no such row.");
  row.open = true;
  fireEvent(row, new Event("toggle"));
  await settle();
  return row;
}

async function press(name: string, within_ = page()) {
  const button = within_.getByRole("button", { name });
  button.focus();
  fireEvent.click(button);
  await settle();
}

function field() {
  return page().getByLabelText<HTMLTextAreaElement>("What the coordinator should know");
}

function fill(text: string) {
  fireEvent.change(field(), { target: { value: text } });
}

/** What the page says of the last act. It is there once more for a screen reader. */
function lastAct() {
  return document.querySelector(".acted > p")?.textContent;
}

test("the notes stand below the entries, each with who changed it last", async () => {
  const older = "Goals\nCount the cars.";
  give(
    { ...GOALS, steps: [...GOALS.steps, step("reworded", "person", 30, { words_before: older })] },
    RATES,
    { ...aNote(59, "Ask first."), steps: [step("written", "person", 5), step("undone", "person", 6)] },
  );
  await open();
  const entries = page().getByRole("region", { name: "Looked up when needed" });
  const notes = page().getByRole("region", { name: "Notes of the coordinator" });
  expect(entries.nextElementSibling).toBe(notes);
  expect(part().getByRole("heading").textContent).toBe("Notes of the coordinator 3");
  expect(part().getByText(/^Only the coordinator and you read these\./)).toBeTruthy();
  expect(lines()).toEqual([
    ["Goals", "Changed by a person"],
    ["The rates are in euros.", "Written by a person"],
    ["Ask first.", "Changed by a person"],
  ]);

  const row = await openRow();
  expect(row.querySelector(".written")?.textContent).toBe(GOALS.text);
  const story = within(row).getByRole("list", { name: "What was done with it" });
  const [wrote, reworded] = [...story.children];
  expect(wrote?.textContent).toMatch(/^The coordinator wrote it, in these words/);
  expect(wrote?.querySelector(".quoted")?.textContent).toBe(older);
  expect(wrote?.querySelector("a")?.getAttribute("href")).toBe("#/runs/talk-1");
  expect(reworded?.textContent).toMatch(/^A person changed it/);
  await press("Undo", within(row));
  expect(server.sent).toEqual([{ method: "POST", path: "/api/points/57/undo", body: {} }]);
  expect(lastAct()).toBe("The decision is taken back.");
});

test("a note from the time when it had a name says who wrote it", async () => {
  // Nobody knows any more in which run that was.
  give({ ...aNote(57, "goals\nCount."), found_by: null, steps: [step("written", "coordinator", 5)] });
  await open();
  expect(lines()).toEqual([["goals", "Written by the coordinator"]]);
  const story = within(await openRow()).getByRole("list", { name: "What was done with it" });
  expect(story.textContent).toMatch(/^The coordinator wrote it/);
  expect(story.querySelector("a")).toBeNull();
});

test("long words of an earlier time are folded", async () => {
  const long = Array.from({ length: 12 }, (_, at) => `line ${String(at)}`).join("\n");
  give({
    ...GOALS,
    steps: [...GOALS.steps, step("reworded", "coordinator", 30, { words_before: long })],
  });
  await open();
  const row = await openRow();
  const fold = within(row).getByText("The words, 12 lines").closest("details");
  expect(fold?.open).toBe(false);
  expect(fold?.querySelector(".quoted")?.textContent).toBe(long);
});

test("a person writes a note, and can take that back at once", async () => {
  give();
  await open();
  expect(part().getByText("None yet.")).toBeTruthy();
  await press("Write a note");
  expect(document.activeElement).toBe(field());
  expect(field().maxLength).toBe(8_000);
  const keep = () => page().getByRole("button", { name: "Write the note" });
  expect(keep()).toHaveProperty("disabled", true);
  fill("  The city closes at noon.\nSo write early.  ");
  const detail = "There are 30 notes, which is the limit.";
  server.answers.set(NOTES, { status: 409, body: { detail } });
  await press("Write the note");
  expect(part().getByRole("alert").textContent).toBe(detail);
  expect(field().value).toContain("So write early.");

  const text = "The city closes at noon.\nSo write early.";
  const note = aNote(60, text, { steps: [step("written", "person", 40)] });
  server.answers.set(NOTES, { status: 201, body: note });
  await press("Write the note");
  expect(server.sent.at(-1)).toEqual({ method: "POST", path: NOTES, body: { text } });
  give(note);
  await changed();
  expect(page().queryByRole("form")).toBeNull();
  expect(lines()).toEqual([["The city closes at noon.", "Written by a person"]]);
  expect(lastAct()).toBe("Written. Note: The city closes at noon.");
  await press("Undo");
  expect(server.sent.at(-1)).toEqual({ method: "POST", path: "/api/points/60/undo", body: {} });
});

test("a person changes the words of a note where it stands", async () => {
  give(GOALS);
  await open();
  await openRow();
  await press("Change");
  expect(field().value).toBe(GOALS.text);
  // Without another word there is nothing to send.
  expect(page().getByRole("button", { name: "Keep the words" })).toHaveProperty("disabled", true);
  fill("Goals\nCount all.");
  await press("Keep the words");
  expect(server.sent).toEqual([
    { method: "PATCH", path: "/api/points/57", body: { text: "Goals\nCount all." } },
  ]);
  expect(lastAct()).toBe("Changed. Note: Goals");
  expect(page().queryByRole("form")).toBeNull();
  expect(rows()[0]?.open).toBe(true);
});

test("a person removes a note without a question, and can take that back", async () => {
  give(GOALS, RATES);
  await open();
  const row = await openRow();
  // What was only written has no undo of its own beside that.
  expect(within(row).queryByRole("button", { name: "Undo" })).toBeNull();
  await press("Remove");
  expect(server.sent).toEqual([{ method: "POST", path: "/api/points/57/take-back", body: {} }]);
  give(RATES);
  await changed();
  expect(lines()).toHaveLength(1);
  expect(lastAct()).toBe("Removed. Note: Goals");
  await press("Undo");
  expect(server.sent.at(-1)).toEqual({ method: "POST", path: "/api/points/57/undo", body: {} });
});

test("the words of a search count for the notes too, and other filters leave them out", async () => {
  give(GOALS, RATES);
  server.gives.set(`${IN_USE}&text=%22count%22+BIKES`, aPointPage([]));
  server.gives.set(`${IN_USE}&text=trains`, aPointPage([]));
  server.gives.set(`${IN_USE}&kind=fact`, aPointPage([anEntry(5)]));
  server.gives.set("/api/projects/parking/points?state=blocked", aPointPage([]));
  await open();
  const search = async (words: string) => {
    fireEvent.change(page().getByRole("searchbox"), { target: { value: words } });
    await settle();
  };
  await search('"count" BIKES ');
  expect(lines()).toEqual([["Goals", "Written by the coordinator"]]);
  await search("trains");
  expect(part().getByText("No note fits.")).toBeTruthy();
  await search("");
  expect(lines()).toHaveLength(2);
  const isThere = () =>
    page().queryByRole("region", { name: "Notes of the coordinator" }) !== null;
  fireEvent.change(page().getByLabelText("Kind"), { target: { value: "fact" } });
  await settle();
  expect(isThere()).toBe(false);
  fireEvent.change(page().getByLabelText("Kind"), { target: { value: "all" } });
  await settle();
  expect(isThere()).toBe(true);
  await press("Blocked 0");
  expect(isThere()).toBe(false);
});

test("many notes come in parts, and a new one takes none of them away", async () => {
  const some = (count: number) =>
    Array.from({ length: count }, (_, at) => aNote(count - at, `note ${String(count - at)}`));
  const rest = () =>
    part().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  give(...some(45));
  await open();
  expect(rows()).toHaveLength(20);
  expect(rest()).toBe("20 of 45Show more");
  expect(part().getByText("45").className).toBe("count");
  await press("Show more", part());
  expect(rest()).toBe("40 of 45Show more");
  give(...some(46));
  await changed();
  expect(rest()).toBe("41 of 46Show more");
  expect(lines()[40]?.[0]).toBe("note 6");
});

test("a link to the notes brings them into sight once everything above is there", async () => {
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  give(GOALS);
  server.gives.set(IN_USE, aPointPage([anEntry(5)], { pinned_characters: 40 }));
  await open(notesAddress("parking"));
  // The entries with and without a pin stand above, and they are still on their way.
  expect(scroll).not.toHaveBeenCalled();
  server.gives.set(`${IN_USE}&pinned=true`, aPointPage([anEntry(6, { pinned: true })]));
  await changed();
  expect(scroll).not.toHaveBeenCalled();
  server.gives.set(`${IN_USE}&pinned=false`, aPointPage([anEntry(5)]));
  await changed();
  const notes = page().getByRole("region", { name: "Notes of the coordinator" });
  expect(scroll.mock.contexts).toEqual([notes]);
  expect(document.activeElement).toBe(notes);
  scroll.mockRestore();
});

test("a note has a page of its own, also after it was taken back", async () => {
  giveOne(GOALS);
  await open(entryAddress("parking", 57));
  const chip = () => page().getByRole("banner").querySelector(".chip")?.textContent;
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("Note 57");
  expect(chip()).toBe("in use");
  expect(page().getByText(/^Only the coordinator and you read it\./)).toBeTruthy();
  expect(page().getByText(/Count the bikes\.$/).className).toBe("written");
  await press("Remove");
  const gone = step("taken_back", "person", 50);
  giveOne({ ...GOALS, state: "taken_back", steps: [...GOALS.steps, gone] });
  await changed();
  expect(chip()).toBe("taken back");
  expect(page().getByText(/The coordinator does not get it any more\.$/)).toBeTruthy();
  expect(page().getByText(/^Taken back by a person/)).toBeTruthy();
  expect(page().queryByRole("button", { name: "Change" })).toBeNull();
  await press("Use it again");
  expect(server.sent.map(({ path }) => path)).toEqual([
    "/api/points/57/take-back",
    "/api/points/57/undo",
  ]);
  expect(lastAct()).toBe("In use again. Note: Goals");
});

test("only a note of this project has its page there", async () => {
  const none = "The memory of this project has no entry with this number.";
  for (const other of [
    aNote(57, "Goals", { project_id: "trains" }),
    aPoint(57, { level: "thread", agent: null }),
    // An agent could once write a note for itself.
    aPoint(57, { kind: "note" }),
  ]) {
    giveOne(other);
    await open(entryAddress("parking", 57));
    expect(page().getByText(none)).toBeTruthy();
    cleanup();
  }
});

test("nobody changes a note of an archived project", async () => {
  const archived: Partial<Project> = { archived_at: "2026-01-03T03:04:05Z" };
  server.gives.set("/api/projects/parking", aProject("parking", archived));
  give(GOALS);
  await open();
  const row = await openRow();
  expect(row.querySelector(".written")?.textContent).toBe(GOALS.text);
  expect(part().queryByRole("button")).toBeNull();
});

test("the notes of a server of an earlier version are not taken for new ones", async () => {
  server.gives.set(NOTES, [{ name: "goals", text: "Count.", written_by: "person" }]);
  await open();
  expect(rows()).toEqual([]);
  expect(part().getByText(/^The server is older than this page\./)).toBeTruthy();
  expect(part().queryByRole("button")).toBeNull();
});
