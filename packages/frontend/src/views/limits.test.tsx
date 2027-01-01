import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { MemoryArchive, Project } from "../api/types";
import {
  FakeServer,
  aClearing,
  aPointPage,
  aProject,
  anArchive,
  join,
  settle,
  tell,
} from "../live/fakeServer";

const PATH = "/api/projects/parking";
const ARCHIVE = `${PATH}/memory/archive`;
const CLEARING = `${ARCHIVE}/clearing`;

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const FILLED = {
  points: 1_240,
  size: 8_300_000,
  unreferenced: aClearing(214),
  with_originals: aClearing(398, { lose_original: 12 }),
};

function give(archive: Partial<MemoryArchive>, project: Partial<Project> = {}) {
  server.gives.set(PATH, aProject("parking", project));
  server.gives.set(ARCHIVE, anArchive(archive));
}

/** Open the page of the memory, and there the part with the limits. */
async function open() {
  server.gives.set(`${PATH}/points?state=in_use`, aPointPage([]));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
  const fold = part().querySelector("details");
  expect(fold?.open).toBe(false);
  fireEvent.click(limits().getByText("Limits and archive"));
}

function part() {
  return screen.getByRole("region", { name: "Limits and archive" });
}

function limits() {
  return within(part());
}

async function press(name: string) {
  const button = limits().getByRole("button", { name });
  button.focus();
  fireEvent.click(button);
  await settle();
}

function asked() {
  return within(limits().getByRole("article", { name: "Make room in the archive" }));
}

/** What the page says that a person did last. */
function said() {
  return document.querySelector(".acted > p")?.textContent;
}

/** What follows from a button, as it stands below it. */
function hintOf(name: string) {
  const id = asked().getByRole("button", { name }).getAttribute("aria-describedby");
  return document.getElementById(id ?? "")?.textContent;
}

/** A search by text that keeps the spaces of the page. French groups digits with its own. */
const AS_WRITTEN = { normalizer: (text: string) => text };

test("a person sets how much of the memory goes along with a task", async () => {
  give({}, { pinned_size: 4_000, directory_size: 3_000, thread_points_size: 2_000 });
  await open();
  const [pinned, directory, ofThread] = [4_000, 3_000, 2_000].map((one) => one.toLocaleString());
  expect(part().textContent).toContain(
    `up to ${String(pinned)} characters of pinned entries, up to ${String(directory)} of the directory of the others, and up to ${String(ofThread)} of the`,
  );
  await press("Change the limits");
  const field = (label: string) => limits().getByLabelText(label);
  fireEvent.change(field("Characters of the pinned entries"), { target: { value: "500" } });
  fireEvent.change(field("Characters of the directory"), { target: { value: "1500" } });
  fireEvent.change(field("Characters of the points of a thread"), { target: { value: "0" } });
  const detail = "The pinned entries have 612 characters.";
  server.answers.set(PATH, { status: 409, body: { detail } });
  await press("Keep the limits");
  expect(limits().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(PATH);
  await press("Keep the limits");
  expect(server.sent.at(-1)?.body).toEqual({
    pinned_size: 500,
    directory_size: 1_500,
    thread_points_size: 0,
    archive_size: 10_000_000,
  });
  expect(limits().queryByRole("form")).toBeNull();
});

test("a server that writes no directory has no size for it", async () => {
  const older = aProject("parking");
  delete older.directory_size;
  give({});
  server.gives.set(PATH, older);
  await open();
  expect(part().textContent).not.toContain("directory");
  await press("Change the limits");
  expect(limits().queryByLabelText("Characters of the directory")).toBeNull();
  await press("Keep the limits");
  expect(server.sent.at(-1)?.body).not.toHaveProperty("directory_size");
});

test("the page says how full the archive is, and that a full one stops nothing", async () => {
  give(FILLED);
  await open();
  const meter = limits().getByRole("meter", { name: "Used of the archive" });
  expect(meter.getAttribute("aria-valuenow")).toBe("8300000");
  const many = (1_240).toLocaleString();
  expect(limits().getByText(`8.3 MB of 10 MB, ${many} points`, AS_WRITTEN)).toBeTruthy();
  expect(limits().queryByText(/The archive is full/)).toBeNull();

  give({ ...FILLED, points: 1, size: 10_000_000, full: true });
  await tell({ what: "memory", project_id: "parking" });
  expect(limits().getByText("10 MB of 10 MB, 1 point")).toBeTruthy();
  expect(limits().getByText(/^The archive is full\. It still takes new points\./)).toBeTruthy();
});

test("a first press shows what would go, and a second button names it", async () => {
  give(FILLED);
  await open();
  await press("Make room");
  expect(server.sent).toEqual([]);
  expect(document.activeElement).toBe(
    limits().getByRole("article", { name: "Make room in the archive" }),
  );
  expect(asked().getByText(/^Nobody can take this back\. Nothing goes of a thread/)).toBeTruthy();
  expect(hintOf("Remove 214 points for good")).toBe(
    "Agents marked them, and nobody took them in. That frees 214 kB.",
  );
  expect(hintOf("Remove 398 points for good")).toBe(
    "These, and the originals of entries that no agent reads any more, and of what closed threads kept. That frees 398 kB. 12 points that stay lose their original. They keep their own words.",
  );
  await press("Keep everything");
  expect(limits().queryByRole("article")).toBeNull();
  expect(server.sent).toEqual([]);

  await press("Make room");
  give({ ...FILLED, unreferenced: aClearing(0), with_originals: aClearing(184) });
  await press("Remove 214 points for good");
  expect(server.sent).toEqual([
    { method: "POST", path: CLEARING, body: { what: "unreferenced", seen: "these 214" } },
  ]);
  expect(limits().queryByRole("article")).toBeNull();
  expect(said()).toBe("214 points were removed from the archive for good.");
  expect(document.activeElement).toBe(limits().getByRole("button", { name: "Make room" }));

  // What the first took is gone, so the second stands alone.
  await press("Make room");
  expect(asked().getAllByRole("button").map((one) => one.textContent)).toEqual([
    "Remove 184 points for good",
    "Keep everything",
  ]);
  expect(hintOf("Remove 184 points for good")).toMatch(/^The originals of entries/);
  await press("Remove 184 points for good");
  expect(server.sent.at(-1)?.body).toEqual({
    what: "with_originals",
    seen: "these 184",
  });
});

test("when others would go by now, nothing goes and the numbers are new", async () => {
  give(FILLED);
  await open();
  await press("Make room");
  const detail = "What would be removed is not the same any more. Nothing was removed.";
  server.answers.set(CLEARING, { status: 409, body: { detail } });
  give({ ...FILLED, unreferenced: aClearing(1), with_originals: aClearing(405) });
  await press("Remove 398 points for good");
  expect(asked().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(CLEARING);
  expect(hintOf("Remove 405 points for good")).toMatch(/That frees 405 kB\. $/);
  await press("Remove 1 point for good");
  expect(server.sent.at(-1)?.body).toEqual({ what: "unreferenced", seen: "these 1" });
  expect(said()).toBe("1 point was removed from the archive for good.");
});

test("where nothing can go the page says why", async () => {
  give({ points: 3, size: 900 });
  await open();
  await press("Make room");
  expect(asked().getByText("Nothing can be removed now")).toBeTruthy();
  expect(asked().getByText(/nothing of the console/)).toBeTruthy();
  await press("Close");
  expect(limits().queryByRole("article")).toBeNull();
});

test("an archived project says how full its archive is and removes nothing", async () => {
  give(FILLED, { archived_at: "2026-01-03T03:04:05Z" });
  await open();
  expect(limits().getByRole("meter", { name: "Used of the archive" })).toBeTruthy();
  expect(limits().queryByRole("button", { name: "Make room" })).toBeNull();
});

test("a person sets how much the archive holds", async () => {
  give(FILLED, { archive_size: 2_500_000 });
  await open();
  await press("Change the limits");
  const field = limits().getByLabelText<HTMLInputElement>("Megabytes of the archive");
  expect(field.value).toBe("2.5");
  fireEvent.change(field, { target: { value: "20" } });
  await press("Keep the limits");
  expect(server.sent[0]?.body).toMatchObject({ archive_size: 20_000_000 });
});

test("a server without an archive says only what it knows", async () => {
  give(FILLED);
  server.gives.delete(ARCHIVE);
  await open();
  expect(limits().getByText("up to 10 MB")).toBeTruthy();
  expect(limits().queryByRole("button", { name: "Make room" })).toBeNull();

  cleanup();
  const older = aProject("parking");
  delete older.archive_size;
  server.gives.set(PATH, older);
  await open();
  expect(limits().queryByText("Archive")).toBeNull();
  await press("Change the limits");
  expect(limits().queryByLabelText("Megabytes of the archive")).toBeNull();
  await press("Keep the limits");
  expect(server.sent[0]?.body).not.toHaveProperty("archive_size");
});

test("a line says that the archive is full and leads to the question what goes", async () => {
  give(FILLED);
  await open();
  const line = () => screen.queryByText(/^The archive of the memory is full/);
  expect(line()).toBeNull();
  give({ ...FILLED, full: true });
  await tell({ what: "memory", project_id: "parking" });
  expect(line()?.textContent).toMatch(/It still takes new points\. Make room$/);
  // It waits for nobody.
  expect(screen.queryByText("needs you")).toBeNull();

  // The part can be folded, and the page can show other points.
  fireEvent.click(limits().getByText("Limits and archive"));
  const toQuestion = async () => {
    fireEvent.click(within(line() ?? document.body).getByRole("button", { name: "Make room" }));
    await settle();
  };
  await toQuestion();
  expect(part().querySelector("details")?.open).toBe(true);
  expect(document.activeElement).toBe(
    limits().getByRole("article", { name: "Make room in the archive" }),
  );
  await press("Keep everything");
  await toQuestion();
  expect(asked().getByText("What is removed for good?")).toBeTruthy();
});

test("in an archived project nobody is asked to make room", async () => {
  give({ ...FILLED, full: true }, { archived_at: "2026-01-03T03:04:05Z" });
  await open();
  expect(screen.queryByText(/^The archive of the memory is full/)).toBeNull();
  expect(limits().getByText(/^The archive is full\. It still takes new points\./)).toBeTruthy();
});

test("a server without a memory has no limits for it", async () => {
  const older = aProject("parking");
  delete older.pinned_size;
  delete older.thread_points_size;
  server.gives.set(PATH, older);
  server.gives.set(`${PATH}/points?state=in_use`, aPointPage([]));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
  expect(screen.queryByRole("region", { name: "Limits and archive" })).toBeNull();
});
