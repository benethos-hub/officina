import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project, ProjectFile } from "../api/types";
import { App } from "../App";
import { FakeServer, aFile, aProject, join, settle, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PROJECT = "/api/projects/parking";
const FILES = `${PROJECT}/files`;

async function open(files: ProjectFile[], project: Partial<Project> = {}) {
  server.gives.set(PROJECT, aProject("parking", project));
  server.gives.set(FILES, files);
  window.location.hash = "#/projects/parking/files";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function entries() {
  return within(page().getByRole("list", { name: "Files" })).getAllByRole("listitem");
}

function entry(name: string) {
  const found = entries().find((one) => one.textContent.startsWith(name));
  if (found === undefined) throw new Error(`no file ${name}`);
  return within(found);
}

async function press(name: string, where = page()) {
  fireEvent.click(where.getByRole("button", { name }));
  await settle();
}

async function pick(file: File) {
  fireEvent.change(page().getByLabelText("File"), { target: { files: [file] } });
  await settle();
}

const sent = () => server.sent.map(({ method, path }) => `${method} ${path}`);

test("the files are a tab of the project and stand in the bar", async () => {
  await open([]);
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  const tab = page().getByRole("link", { name: "Files" });
  expect(tab.getAttribute("aria-current")).toBe("page");
  expect(tab.getAttribute("href")).toBe("#/projects/parking/files");
  expect(document.title).toBe("Files of parking - agent-xt");
  expect(page().getByText(/No file yet/)).toBeTruthy();
});

test("a file shows its size, its kind and who saved it, and its name saves it", async () => {
  await open([
    aFile("fees.csv", {
      version: 3,
      size: 48_600,
      run_id: "r",
      thread_id: "t",
      thread: "Weekend rates",
    }),
    aFile("notes.md", { kind: "text/markdown", size: 1 }),
    aFile("table.xlsx", { run_id: "alone", kind: "application/octet-stream" }),
  ]);
  expect(entries()).toHaveLength(3);

  const fees = entry("fees.csv");
  const [name, thread] = fees.getAllByRole("link");
  expect(name?.getAttribute("href")).toBe(`${FILES}/fees.csv/content?version=3`);
  expect(name?.hasAttribute("download")).toBe(true);
  expect(thread?.textContent).toBe("Weekend rates");
  expect(thread?.getAttribute("href")).toBe("#/threads/t");
  expect(fees.getByText(/^Version 3, CSV table, saved/)).toBeTruthy();
  expect(fees.getByText("49 kB")).toBeTruthy();
  expect(fees.getByRole("button", { name: "All versions of fees.csv" })).toBeTruthy();

  // One version alone has no list of versions.
  const notes = entry("notes.md");
  expect(notes.getByText(/^Markdown text, saved by a person$/)).toBeTruthy();
  expect(notes.getByText("1 byte")).toBeTruthy();
  expect(notes.queryByRole("button", { name: /All versions/ })).toBeNull();

  // A run without a thread leads to the run. Nothing is said of a kind nobody knows.
  expect(entry("table.xlsx").getByText(/^Saved by an agent of/)).toBeTruthy();
  expect(entry("table.xlsx").getByRole("link", { name: "a run" }).getAttribute("href")).toBe(
    "#/runs/alone",
  );
});

test("a file of the coordinator leads to its run in the console", async () => {
  const saved = { run_id: "talk-3", thread_id: "talk", thread: "Console" };
  const kind = "text/markdown";
  const plan = aFile("plan.md", { version: 2, kind, by_coordinator: true, ...saved });
  await open([plan]);
  const row = entry("plan.md");
  expect(row.getByText(/^Version 2, Markdown text, saved/).textContent).toMatch(
    /by the coordinator in a run$/,
  );
  expect(row.getByRole("link", { name: "a run" }).getAttribute("href")).toBe("#/runs/talk-3");
  // The console is named like a thread and is none of the threads.
  expect(row.queryByText(/thread|Console/)).toBeNull();

  server.gives.set(`${FILES}/plan.md`, [plan, aFile("plan.md")]);
  await press("All versions of plan.md");
  const versions = within(page().getByRole("list", { name: "Versions of plan.md" }));
  const [newest, first] = versions.getAllByRole("listitem");
  expect(newest?.textContent).toMatch(/ by the coordinator in a run$/);
  expect(first?.textContent).toMatch(/ by a person$/);
});

test("the versions of a file are loaded when a person asks for them", async () => {
  await open([aFile("fees.csv", { version: 2, thread_id: "t", thread: "Rates" })]);
  expect(server.asked).not.toContain(`${FILES}/fees.csv`);
  server.gives.set(`${FILES}/fees.csv`, [
    aFile("fees.csv", { version: 2, thread_id: "t", thread: "Rates" }),
    aFile("fees.csv", { version: 1, size: 999 }),
  ]);
  await press("All versions of fees.csv");
  expect(server.asked).toContain(`${FILES}/fees.csv`);
  const versions = within(page().getByRole("list", { name: "Versions of fees.csv" }));
  const [newest, first] = versions.getAllByRole("listitem");
  expect(newest?.querySelector("a")?.getAttribute("href")).toBe(
    `${FILES}/fees.csv/content?version=2`,
  );
  expect(newest?.textContent).toMatch(/^Version 22\.3 kB, saved .* by the thread Rates$/);
  expect(first?.querySelector("a")?.getAttribute("href")).toBe(
    `${FILES}/fees.csv/content?version=1`,
  );
  expect(first?.textContent).toMatch(/^Version 1999 bytes, saved .* by a person$/);

  await press("All versions of fees.csv");
  expect(page().queryByRole("list", { name: "Versions of fees.csv" })).toBeNull();
});

test("a file of a person is saved under a name that the server takes", async () => {
  await open([aFile("my-fees.csv", { version: 4 })]);
  expect(page().queryByRole("form", { name: "Add a file" })).toBeNull();
  await press("Add a file");
  const form = () => within(page().getByRole("form", { name: "Add a file" }));
  expect(form().getByText(/at most 20 MB.*at most 1 GB together/)).toBeTruthy();
  // Nothing can be sent before a file is picked.
  expect(form().getByRole("button", { name: "Save the file" })).toHaveProperty(
    "disabled",
    true,
  );

  const file = new File(["a;b"], "my fees.csv", { type: "text/csv" });
  await pick(file);
  const name = form().getByLabelText("Name in the project");
  expect(name).toHaveProperty("value", "my-fees.csv");
  expect(form().getByText(/is named "my fees.csv" on your machine/)).toBeTruthy();
  expect(form().getByText(/This one becomes its version 5\./)).toBeTruthy();

  await press("Save the file");
  expect(server.sent).toEqual([
    { method: "POST", path: `${FILES}/my-fees.csv`, body: file },
  ]);
  // The form closes, and the list follows the change that the server tells.
  expect(page().queryByRole("form", { name: "Add a file" })).toBeNull();
  server.gives.set(FILES, [aFile("my-fees.csv", { version: 5 })]);
  await tell({ what: "project", project_id: "parking" });
  expect(entry("my-fees.csv").getByText(/^Version 5,/)).toBeTruthy();
});

test("a name that the server refuses is not sent", async () => {
  await open([]);
  await press("Add a file");
  await pick(new File(["x"], "notes.txt"));
  const save = () => page().getByRole("button", { name: "Save the file" });
  expect(save()).toHaveProperty("disabled", false);
  // A name that fits has no word on the machine and none on a version.
  expect(page().queryByText(/on your machine/)).toBeNull();
  expect(page().queryByText(/becomes its version/)).toBeNull();

  fireEvent.change(page().getByLabelText("Name in the project"), {
    target: { value: "my notes.txt" },
  });
  expect(page().getByRole("alert").textContent).toMatch(/one word with an ending/);
  expect(save()).toHaveProperty("disabled", true);

  fireEvent.change(page().getByLabelText("Name in the project"), {
    target: { value: "nul.txt" },
  });
  expect(page().getByRole("alert").textContent).toBe(
    "Windows keeps this name for a device.",
  );
  fireEvent.submit(page().getByRole("form", { name: "Add a file" }));
  await settle();
  expect(server.sent).toEqual([]);
});

test("a file that is too large is not sent", async () => {
  await open([]);
  await press("Add a file");
  const large = new File(["x"], "film.mp4");
  Object.defineProperty(large, "size", { value: 20_000_001 });
  await pick(large);
  expect(page().getByRole("alert").textContent).toBe(
    "The file has 20 MB. A file has at most 20 MB.",
  );
  expect(page().getByRole("button", { name: "Save the file" })).toHaveProperty(
    "disabled",
    true,
  );

  // A file at the limit goes.
  const fits = new File(["x"], "film.mp4");
  Object.defineProperty(fits, "size", { value: 20_000_000 });
  await pick(fits);
  expect(page().queryByRole("alert")).toBeNull();
  await press("Save the file");
  expect(sent()).toEqual([`POST ${FILES}/film.mp4`]);
});

test("the form says why the server refused a file and stays open", async () => {
  await open([]);
  server.answers.set(`${FILES}/notes.txt`, {
    status: 409,
    body: { detail: "The files of the project are too large together." },
  });
  await press("Add a file");
  await pick(new File(["x"], "notes.txt"));
  await press("Save the file");
  const form = within(page().getByRole("form", { name: "Add a file" }));
  expect(form.getByRole("alert").textContent).toBe(
    "The files of the project are too large together.",
  );
  await press("Cancel");
  expect(page().queryByRole("form", { name: "Add a file" })).toBeNull();
});

test("a file is removed after a question, with all its versions", async () => {
  await open([aFile("fees.csv", { version: 3 }), aFile("notes.md")]);
  await press("Remove fees.csv");
  expect(
    entry("fees.csv").getByText(
      "Remove fees.csv with all its 3 versions? Nobody can take that back.",
    ),
  ).toBeTruthy();
  await press("Keep it");
  expect(page().queryByText(/Nobody can take that back/)).toBeNull();
  expect(server.sent).toEqual([]);

  await press("Remove notes.md");
  expect(
    entry("notes.md").getByText("Remove notes.md? Nobody can take that back."),
  ).toBeTruthy();
  await press("Remove the file");
  expect(sent()).toEqual([`DELETE ${FILES}/notes.md`]);

  server.gives.set(FILES, [aFile("fees.csv", { version: 3 })]);
  await tell({ what: "project", project_id: "parking" });
  expect(entries()).toHaveLength(1);
});

test("a project with its files on a disk takes none and hands none out", async () => {
  await open([aFile("fees.csv", { version: 2, thread_id: "t", thread: "Rates" })], {
    files_at: "disk",
  });
  expect(page().getByText(/lie on a disk of the workers/)).toBeTruthy();
  expect(page().queryByRole("button", { name: "Add a file" })).toBeNull();
  // The name is no download. The thread is still a link.
  const links = entry("fees.csv").getAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual(["Rates"]);

  server.gives.set(`${FILES}/fees.csv`, [
    aFile("fees.csv", { version: 2 }),
    aFile("fees.csv"),
  ]);
  await press("All versions of fees.csv");
  const versions = page().getByRole("list", { name: "Versions of fees.csv" });
  expect(versions.querySelector("a")).toBeNull();
  expect(versions.textContent).toMatch(/Version 2.*Version 1/);

  await press("Remove fees.csv");
  expect(
    page().getByText("Take fees.csv out of the list? The file stays on the disk."),
  ).toBeTruthy();
  await press("Take it out");
  expect(sent()).toEqual([`DELETE ${FILES}/fees.csv`]);
});

test("a project on a disk without a file says that no agent saved one", async () => {
  await open([], { files_at: "disk" });
  expect(page().getByText("No agent saved a file yet.")).toBeTruthy();
});

test("a server that says nothing on the place keeps the files itself", async () => {
  const older = aProject("parking");
  delete older.files_at;
  server.gives.set(PROJECT, older);
  server.gives.set(FILES, [aFile("fees.csv")]);
  window.location.hash = "#/projects/parking/files";
  render(<App />);
  await join();
  expect(page().getByRole("button", { name: "Add a file" })).toBeTruthy();
  expect(entry("fees.csv").getByRole("link", { name: "fees.csv" })).toBeTruthy();
});
