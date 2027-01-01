import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { RemovedFile } from "../api/removedFiles";
import type { Project } from "../api/types";
import { App } from "../App";
import { FakeServer, aFile, aProject, join, settle, tell } from "../live/fakeServer";

const PROJECT = "/api/projects/parking";
const REMOVED = `${PROJECT}/removed-files`;

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function aRemoved(name: string, changes: Partial<RemovedFile> = {}): RemovedFile {
  return {
    id: `id-of-${name}`,
    name,
    kind: "text/csv",
    belongs_to: "results",
    size: 48_600,
    versions: 1,
    removed_at: "2026-01-02T03:04:05Z",
    removed_by: "coordinator",
    removed_by_user: null,
    gone_at: "2026-02-01T03:04:05Z",
    name_taken: false,
    ...changes,
  };
}

function give(files: RemovedFile[], filter = "belongs_to=results") {
  server.gives.set(`${REMOVED}?${filter}`, { files, more: false, total: files.length });
}

async function open(project: Partial<Project> = {}, address = "results") {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set(PROJECT, aProject("parking", project));
  server.giveFiles("parking", [aFile("plan.md", { belongs_to: "results" })]);
  window.location.hash = `#/projects/parking/${address}`;
  render(<App />);
  await join();
}

function rows() {
  return within(screen.getByRole("list", { name: "Removed files" })).getAllByRole("listitem");
}

async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
}

const sent = () => server.sent.map(({ method, path, body }) => [method, path, body]);

test("nothing is said of removed files while there is none", async () => {
  give([]);
  await open();
  expect(screen.queryByText("Removed files")).toBeNull();
});

test("a server without the list shows the page without it", async () => {
  await open();
  expect(screen.getByRole("list", { name: "Results" })).toBeDefined();
  expect(screen.queryByText("Removed files")).toBeNull();
});

test.each([
  [true, "server", "Remove plan.md? You can bring it back for 30 days."],
  [false, "server", "Remove plan.md? Nobody can take that back."],
  [
    true,
    "disk",
    "Take plan.md out of the list? The file stays on the disk. It can come back to the list for 30 days.",
  ],
  [false, "disk", "Take plan.md out of the list? The file stays on the disk."],
] as const)("a server that keeps removed files: %s, files at the %s", async (keeps, at, said) => {
  if (keeps) {
    give([]);
    server.gives.set(REMOVED, { files: [], more: false, total: 0 });
  }
  await open({ files_at: at });
  await press("Remove plan.md");
  expect(screen.getByText(said)).toBeDefined();
});

test("an attachment says the same before it goes", async () => {
  server.gives.set(REMOVED, { files: [], more: false, total: 0 });
  await open({}, "attachments");
  server.giveFiles("parking", [aFile("fees.csv")]);
  await tell({ what: "project", project_id: "parking" });
  await press("Remove fees.csv");
  expect(screen.getByText("Remove fees.csv? You can bring it back for 30 days.")).toBeDefined();
});

test("a removed file comes back with one press, and the list follows", async () => {
  give([aRemoved("fees.csv", { versions: 3 }), aRemoved("signs.csv")]);
  await open();
  expect(screen.getByText("Removed files")).toBeDefined();
  expect(rows().map((row) => row.querySelector(".filename")?.textContent)).toEqual([
    "fees.csv",
    "signs.csv",
  ]);
  expect(rows()[0]?.textContent).toMatch(/3 versions, CSV table, removed .*gone for good/);
  await press("Bring fees.csv back");
  expect(sent()).toEqual([["POST", `${REMOVED}/id-of-fees.csv/bring-back`, undefined]]);
  give([aRemoved("signs.csv")]);
  await tell({ what: "project", project_id: "parking" });
  expect(rows()).toHaveLength(1);
});

test("a file whose name is taken comes back under another one", async () => {
  give([aRemoved("fees.csv", { name_taken: true })]);
  await open();
  await press("Bring fees.csv back");
  expect(sent()).toEqual([]);
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Bring it back" });
  expect(button.disabled).toBe(true);
  const field = screen.getByLabelText("New name");
  fireEvent.change(field, { target: { value: "no ending" } });
  expect(screen.getByRole("alert").textContent).toMatch(/^A name is one word/);
  fireEvent.change(field, { target: { value: "fees-old.csv" } });
  const path = `${REMOVED}/id-of-fees.csv/bring-back`;
  server.answers.set(path, { status: 409, body: { detail: "That name is taken too." } });
  await press("Bring it back");
  expect(screen.getByRole("alert").textContent).toBe("That name is taken too.");
  expect(sent()).toEqual([["POST", path, { name: "fees-old.csv" }]]);
});

test("a refusal without a known reason stands at the file", async () => {
  // The name was taken after the list was loaded.
  give([aRemoved("fees.csv")]);
  await open();
  server.answers.set(`${REMOVED}/id-of-fees.csv/bring-back`, {
    status: 409,
    body: { detail: "The name is taken." },
  });
  await press("Bring fees.csv back");
  expect(rows()[0]?.textContent).toContain("The name is taken.");
});

test("a file is removed for good after a question", async () => {
  give([aRemoved("fees.csv", { versions: 3 })]);
  await open();
  await press("Remove fees.csv for good");
  expect(
    screen.getByText(
      "Remove fees.csv for good, with all its 3 versions? Nobody can take that back.",
    ),
  ).toBeDefined();
  expect(sent()).toEqual([]);
  await press("Remove it for good");
  expect(sent()).toEqual([["DELETE", `${REMOVED}/id-of-fees.csv`, undefined]]);
});

test("on a disk the list alone changes, and no file gets another name", async () => {
  give([aRemoved("fees.csv", { name_taken: true })]);
  await open({ files_at: "disk" });
  const path = `${REMOVED}/id-of-fees.csv/bring-back`;
  server.answers.set(path, { status: 409, body: { detail: "The list has this file." } });
  await press("Bring fees.csv back");
  expect(sent()).toEqual([["POST", path, undefined]]);
  expect(screen.getByRole("alert").textContent).toBe("The list has this file.");
  await press("Remove fees.csv for good");
  expect(screen.getByText(/^Take fees\.csv out for good\? The file stays/)).toBeDefined();
});

test("the removed attachments stand at the attachments, with a search in all of them", async () => {
  const many = Array.from({ length: 24 }, (_, at) =>
    aRemoved(`sheet-${String(at)}.csv`, { belongs_to: "attachments" }),
  );
  give(many, "belongs_to=attachments");
  await open({}, "attachments");
  expect(rows()).toHaveLength(20);
  await press("Show more");
  expect(rows()).toHaveLength(24);
  const search = screen.getByLabelText("Find a removed file");
  give([], "belongs_to=attachments&text=plan");
  fireEvent.change(search, { target: { value: "plan" } });
  await settle();
  expect(screen.getByText("No removed file fits.")).toBeDefined();
  give(many.slice(3, 4), "belongs_to=attachments&text=sheet-3");
  fireEvent.change(search, { target: { value: "sheet-3" } });
  await settle();
  expect(rows()).toHaveLength(1);
});
