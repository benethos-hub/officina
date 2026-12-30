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

async function open() {
  window.location.hash = "#/projects/parking/settings";
  render(<App />);
  await join();
}

function card() {
  return within(screen.getByRole("region", { name: "Memory" }));
}

async function press(name: string) {
  const button = card().getByRole("button", { name });
  button.focus();
  fireEvent.click(button);
  await settle();
}

function asked() {
  return within(card().getByRole("article", { name: "Make room in the archive" }));
}

/** What follows from a button, as it stands below it. */
function hintOf(name: string) {
  const id = asked().getByRole("button", { name }).getAttribute("aria-describedby");
  return document.getElementById(id ?? "")?.textContent;
}

test("the card says how full the archive is, and that a full one stops nothing", async () => {
  give(FILLED);
  await open();
  const meter = card().getByRole("meter", { name: "Used of the archive" });
  expect(meter.getAttribute("aria-valuenow")).toBe("8300000");
  const many = (1_240).toLocaleString();
  expect(card().getByText(`8.3 MB of 10 MB, ${many} points`)).toBeTruthy();
  expect(card().queryByText(/The archive is full/)).toBeNull();

  give({ ...FILLED, points: 1, size: 10_000_000, full: true });
  await tell({ what: "memory", project_id: "parking" });
  expect(card().getByText("10 MB of 10 MB, 1 point")).toBeTruthy();
  expect(card().getByText(/^The archive is full\. It still takes new points\./)).toBeTruthy();
});

test("a first press shows what would go, and a second button names it", async () => {
  give(FILLED);
  await open();
  await press("Make room");
  expect(server.sent).toEqual([]);
  expect(document.activeElement).toBe(
    card().getByRole("article", { name: "Make room in the archive" }),
  );
  expect(asked().getByText(/^Nobody can take this back\. Nothing goes of a thread/)).toBeTruthy();
  expect(hintOf("Remove 214 points for good")).toBe(
    "Agents marked them, and nobody took them in. That frees 214 kB.",
  );
  expect(hintOf("Remove 398 points for good")).toBe(
    "These, and the originals of entries that no agent reads any more, and of what closed threads kept. That frees 398 kB. 12 points that stay lose their original. They keep their own words.",
  );
  await press("Keep everything");
  expect(card().queryByRole("article")).toBeNull();
  expect(server.sent).toEqual([]);

  await press("Make room");
  give({ ...FILLED, unreferenced: aClearing(0), with_originals: aClearing(184) });
  await press("Remove 214 points for good");
  expect(server.sent).toEqual([
    { method: "POST", path: CLEARING, body: { what: "unreferenced", seen: "these 214" } },
  ]);
  expect(card().queryByRole("article")).toBeNull();
  const said = "214 points were removed from the archive for good.";
  expect(card().getAllByText(said).length).toBeGreaterThan(0);
  expect(document.activeElement).toBe(card().getByRole("button", { name: "Make room" }));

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
  expect(card().getAllByText("1 point was removed from the archive for good.")).toBeTruthy();
});

test("where nothing can go the card says why", async () => {
  give({ points: 3, size: 900 });
  await open();
  await press("Make room");
  expect(asked().getByText("Nothing can be removed now")).toBeTruthy();
  expect(asked().getByText(/nothing of the console/)).toBeTruthy();
  await press("Close");
  expect(card().queryByRole("article")).toBeNull();
});

test("an archived project says how full its archive is and removes nothing", async () => {
  give(FILLED, { archived_at: "2026-01-03T03:04:05Z" });
  await open();
  expect(card().getByRole("meter", { name: "Used of the archive" })).toBeTruthy();
  expect(card().queryByRole("button", { name: "Make room" })).toBeNull();
});

test("a person sets how much the archive holds", async () => {
  give(FILLED, { archive_size: 2_500_000 });
  await open();
  await press("Change");
  const field = card().getByLabelText<HTMLInputElement>("Megabytes of the archive");
  expect(field.value).toBe("2.5");
  fireEvent.change(field, { target: { value: "20" } });
  await press("Keep the settings");
  expect(server.sent[0]?.body).toMatchObject({ archive_size: 20_000_000 });
});

test("a server without an archive says only what it knows", async () => {
  give(FILLED);
  server.gives.delete(ARCHIVE);
  await open();
  expect(card().getByText("up to 10 MB")).toBeTruthy();
  expect(card().queryByRole("button", { name: "Make room" })).toBeNull();

  cleanup();
  const older = aProject("parking");
  delete older.archive_size;
  server.gives.set(PATH, older);
  await open();
  expect(card().queryByText("Archive")).toBeNull();
  await press("Change");
  expect(card().queryByLabelText("Megabytes of the archive")).toBeNull();
  await press("Keep the settings");
  expect(server.sent[0]?.body).not.toHaveProperty("archive_size");
});

test("the page of the memory says that the archive is full and leads to its card", async () => {
  give(FILLED);
  server.gives.set(`${PATH}/points?state=in_use`, aPointPage([]));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
  const line = () => screen.queryByText(/^The archive of the memory is full/);
  expect(line()).toBeNull();
  give({ ...FILLED, full: true });
  await tell({ what: "memory", project_id: "parking" });
  expect(line()?.textContent).toMatch(/It still takes new points\. Make room in the settings$/);
  // It waits for nobody.
  expect(screen.queryByText("needs you")).toBeNull();
  const way = screen.getByRole("link", { name: "Make room in the settings" });
  expect(way.getAttribute("href")).toBe("#/projects/parking/settings/memory");

  window.location.hash = way.getAttribute("href") ?? "";
  await settle();
  expect(document.activeElement).toBe(screen.getByRole("region", { name: "Memory" }));

  // In an archived project nobody can make room.
  cleanup();
  give({ ...FILLED, full: true }, { archived_at: "2026-01-03T03:04:05Z" });
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
  expect(line()).toBeNull();
});
