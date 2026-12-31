import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project, ProjectFile } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aFile,
  aFilePage,
  aProject,
  join,
  settle,
  tell,
} from "../live/fakeServer";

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
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set(PROJECT, aProject("parking", project));
  server.giveFiles("parking", files);
  window.location.hash = "#/projects/parking/results";
  render(<App />);
  await join();
}

/** A file that an agent of a thread saved first. */
function aResult(name: string, changes: Partial<ProjectFile> = {}): ProjectFile {
  return aFile(name, { run_id: "r", thread_id: "t", thread: "Rates", ...changes });
}

const OF_PERSON = { run_id: null, thread_id: null, thread: null, belongs_to: "results" } as const;

function page() {
  return within(screen.getByRole("main"));
}

function names() {
  const rows = within(page().getByRole("list", { name: "Results" })).getAllByRole("listitem");
  return rows.map((one) => one.querySelector("a, .filename")?.textContent);
}

function entry(name: string) {
  const list = within(page().getByRole("list", { name: "Results" }));
  const found = list.getAllByRole("listitem").find((one) => one.textContent.startsWith(name));
  if (found === undefined) throw new Error(`no result ${name}`);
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

test("the results are a page of the project, and what a person gave is not there", async () => {
  await open([aFile("fees.csv"), aResult("report.docx"), aResult("signs.md")]);
  const rows = page().getByRole("navigation", { name: "Pages of parking" });
  const tab = within(rows).getByRole("link", { name: "Results" });
  expect(tab.getAttribute("aria-current")).toBe("page");
  expect(tab.getAttribute("href")).toBe("#/projects/parking/results");
  expect(screen.getByTitle("Results of the project").getAttribute("aria-current")).toBe("page");
  expect(document.title).toBe("Results of parking - Officina");
  expect(page().getByText(/^Agents save here what they made\./)).toBeTruthy();
  expect(names()).toEqual(["report.docx", "signs.md"]);
  // A person adds what agents read, and that has a page of its own.
  expect(page().queryByRole("button", { name: /^Add/ })).toBeNull();
});

test("all results are taken along as one archive, where there are some", async () => {
  await open([aResult("report.docx")]);
  const all = page().getByRole("link", { name: "Download all results" });
  expect(all.getAttribute("href")).toBe(`${PROJECT}/results/download`);
  expect(all.hasAttribute("download")).toBe(true);
  // A search does not take the button away. The archive holds every result.
  fireEvent.change(page().getByLabelText("Find a result"), { target: { value: "none" } });
  await settle();
  expect(page().getByRole("link", { name: "Download all results" })).toBeTruthy();

  cleanup();
  await open([aFile("fees.csv")]);
  expect(page().getByText("No result yet.")).toBeTruthy();
  expect(page().queryByRole("link", { name: "Download all results" })).toBeNull();
});

test("a result shows its size, its kind and who saved it, and its name saves it", async () => {
  await open([
    aResult("fees.csv", { version: 3, size: 48_600, thread: "Weekend rates" }),
    aFile("notes.md", { kind: "text/markdown", size: 1, ...OF_PERSON }),
    aFile("table.xlsx", { run_id: "alone", kind: "application/octet-stream" }),
  ]);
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
  expect(notes.getByText(/^Markdown text, saved .*by a person$/)).toBeTruthy();
  expect(notes.getByText("1 byte")).toBeTruthy();
  expect(notes.queryByRole("button", { name: /All versions/ })).toBeNull();

  // A run without a thread leads to the run. Nothing is said of a kind nobody knows.
  expect(entry("table.xlsx").getByText(/^Saved .*by an agent of/)).toBeTruthy();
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
});

test("the versions of a result are loaded when a person asks for them", async () => {
  await open([aResult("fees.csv", { version: 2 })]);
  expect(server.asked).not.toContain(`${FILES}/fees.csv`);
  server.gives.set(`${FILES}/fees.csv`, [
    aResult("fees.csv", { version: 2 }),
    aFile("fees.csv", { size: 999, ...OF_PERSON }),
  ]);
  await press("All versions of fees.csv");
  expect(server.asked).toContain(`${FILES}/fees.csv`);
  const versions = within(page().getByRole("list", { name: "Versions of fees.csv" }));
  const [newest, first] = versions.getAllByRole("listitem");
  expect(newest?.querySelector("a")?.getAttribute("href")).toBe(
    `${FILES}/fees.csv/content?version=2`,
  );
  expect(newest?.querySelector("small")?.textContent).toMatch(
    /^2\.3 kB, saved .* by the thread Rates$/,
  );
  expect(first?.querySelector("a")?.getAttribute("href")).toBe(
    `${FILES}/fees.csv/content?version=1`,
  );
  expect(first?.querySelector("small")?.textContent).toMatch(
    /^999 bytes, saved .* by a person$/,
  );

  await press("All versions of fees.csv");
  expect(page().queryByRole("list", { name: "Versions of fees.csv" })).toBeNull();
});

test("a person looks at a result, and at an earlier version of it", async () => {
  await open([aResult("fees.csv", { version: 2 })]);
  const dialog = () => within(screen.getByRole("dialog", { name: "Preview of fees.csv" }));
  await press("Preview fees.csv");
  expect(dialog().getByText("CSV table, 2.3 kB, version 2")).toBeTruthy();
  await press("Close", dialog());
  expect(screen.queryByRole("dialog")).toBeNull();

  server.gives.set(`${FILES}/fees.csv`, [
    aResult("fees.csv", { version: 2 }),
    aResult("fees.csv", { size: 999 }),
  ]);
  await press("All versions of fees.csv");
  await press("Preview version 1 of fees.csv");
  // The first version is named too, since there are others.
  expect(dialog().getByText("CSV table, 999 bytes, version 1")).toBeTruthy();
  expect(
    dialog().getByRole("link", { name: "Download fees.csv" }).getAttribute("href"),
  ).toBe(`${FILES}/fees.csv/content?version=1`);
});

test("a file that no page can show has the button for its download in the row", async () => {
  const kind = "application/zip";
  await open([aResult("all.zip", { kind, version: 2 }), aResult("fees.csv")]);
  const button = entry("all.zip").getByRole("link", { name: "Download all.zip" });
  expect(button.textContent).toBe("Download");
  expect(button.getAttribute("href")).toBe(`${FILES}/all.zip/content?version=2`);
  expect(button.hasAttribute("download")).toBe(true);
  expect(entry("all.zip").queryByRole("button", { name: /^Preview/ })).toBeNull();
  // The preview of the other one has it in its window.
  expect(entry("fees.csv").queryByRole("link", { name: /^Download/ })).toBeNull();

  server.gives.set(`${FILES}/all.zip`, [
    aResult("all.zip", { kind, version: 2 }),
    aResult("all.zip", { kind }),
  ]);
  await press("All versions of all.zip");
  const first = page().getByRole("link", { name: "Download version 1 of all.zip" });
  expect(first.getAttribute("href")).toBe(`${FILES}/all.zip/content?version=1`);
});

test("a person gives a result a new version, and it stays a result", async () => {
  await open([aResult("report.docx", { version: 2 })]);
  await press("New version of report.docx");
  const form = () => within(page().getByRole("form", { name: "A new version of report.docx" }));
  expect(form().getByText(/^It becomes version 3 of report\.docx\./)).toBeTruthy();
  // The name stays, so nobody is asked for one.
  expect(form().queryByRole("textbox")).toBeNull();
  const save = form().getByRole("button", { name: "Save the version" });
  expect(save).toHaveProperty("disabled", true);
  fireEvent.submit(page().getByRole("form", { name: "A new version of report.docx" }));
  await settle();
  expect(server.sent).toEqual([]);

  await pick(new File(["x"], "report with corrections.DOCX"));
  expect(form().queryByText(/another ending/)).toBeNull();
  await pick(new File(["x"], "report.pdf"));
  expect(form().getByText(/has another ending\. It is kept as report\.docx/)).toBeTruthy();
  const file = new File(["x"], "corrected.docx");
  await pick(file);
  await press("Save the version");
  expect(server.sent).toEqual([
    { method: "POST", path: `${FILES}/report.docx?belongs_to=results`, body: file },
  ]);
  expect(page().queryByRole("form")).toBeNull();
});

test("a version that is refused says why, and one that is too large is not sent", async () => {
  await open([aResult("film.mp4")]);
  await press("New version of film.mp4");
  const large = new File(["x"], "film.mp4");
  Object.defineProperty(large, "size", { value: 20_000_001 });
  await pick(large);
  expect(page().getByRole("alert").textContent).toBe(
    "The file has 20 MB. A file has at most 20 MB.",
  );
  expect(page().getByRole("button", { name: "Save the version" })).toHaveProperty(
    "disabled",
    true,
  );

  const detail = "The files of the project are too large together.";
  server.answers.set(`${FILES}/film.mp4?belongs_to=results`, { status: 409, body: { detail } });
  await pick(new File(["x"], "film.mp4"));
  await press("Save the version");
  expect(page().getByRole("alert").textContent).toBe(detail);
  await press("Cancel");
  expect(page().queryByRole("form")).toBeNull();
});

/** What the server finds when it is asked for some of so many results. */
function finds(asked: string, files: ProjectFile[], total: number) {
  server.gives.set(`${PROJECT}/results?${asked}`, aFilePage(files, { total }));
}

/** The line below the list with its button. */
function rest() {
  return page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
}

async function choose(what: string, value: string) {
  fireEvent.change(page().getByRole("combobox", { name: what }), { target: { value } });
  await settle();
}

test("the server finds a result by its name or by its thread", async () => {
  const all = [aResult("fees.csv"), aResult("Report.docx"), aResult("report-2.docx")];
  await open(all);
  const field = page().getByRole("searchbox", { name: "Find a result" });
  const find = async (value: string) => {
    fireEvent.change(field, { target: { value } });
    await settle();
  };
  finds("text=report", all.slice(1), 3);
  await find(" report");
  expect(names()).toEqual(["Report.docx", "report-2.docx"]);
  finds("text=Rates", all, 3);
  await find("Rates");
  expect(names()).toHaveLength(3);
  finds("text=signs", [], 3);
  await find("signs");
  expect(page().queryByRole("list", { name: "Results" })).toBeNull();
  expect(page().getByText("No result fits.")).toBeTruthy();
  await find("");
  expect(names()).toHaveLength(3);
});

test("a person picks the kind of the results and their order", async () => {
  const [report, fees] = [aResult("report.docx"), aResult("fees.csv")];
  await open([report, fees]);
  const kinds = page().getByRole<HTMLSelectElement>("combobox", { name: "Kind" });
  expect([...kinds.options].map(({ textContent }) => textContent)).toEqual([
    "All kinds (2)",
    "Pictures (0)",
    "Documents (1)",
    "Tables (1)",
    "Text and code (0)",
    "Others (0)",
  ]);
  finds("order=name", [fees, report], 2);
  await choose("Order", "name");
  expect(names()).toEqual(["fees.csv", "report.docx"]);
  finds("group=document&order=name", [report], 2);
  await choose("Kind", "document");
  expect(names()).toEqual(["report.docx"]);
  finds("group=document", [report], 2);
  await choose("Order", "newest");
  await choose("Kind", "all");
  expect(names()).toEqual(["report.docx", "fees.csv"]);
});

test("many results come in parts, and another kind begins anew", async () => {
  const some = Array.from({ length: 57 }, (_, at) => aResult(`day-${String(57 - at)}.csv`));
  await open(some);
  expect(names()).toHaveLength(20);
  expect(rest()).toBe("20 of 57Show more");
  await press("Show more");
  await press("Show more");
  expect(names()).toHaveLength(57);
  expect(rest()).toBeUndefined();
  const { by_group } = aFilePage([...some, aResult("plan.png")]);
  const page = aFilePage(some, { total: 58, by_group });
  server.gives.set(`${PROJECT}/results?group=table`, page);
  await choose("Kind", "table");
  // The number is of those that fit.
  expect(rest()).toBe("20 of 57Show more");
});

test("a result is removed after a question, with all its versions", async () => {
  await open([aResult("fees.csv", { version: 3 }), aResult("notes.md")]);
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
  expect(server.sent).toEqual([
    { method: "DELETE", path: `${FILES}/notes.md`, body: undefined },
  ]);
  server.giveFiles("parking", [aResult("fees.csv", { version: 3 })]);
  await tell({ what: "project", project_id: "parking" });
  expect(names()).toEqual(["fees.csv"]);
});

test("a copy names its file in the repository, and what a person does stays here", async () => {
  const docs = { copy_of: "docs/ABOUT.md", kind: "text/markdown" };
  await open([aResult("ABOUT.md", { version: 2, ...docs }), aResult("fees.csv")]);
  const hint = () => page().getByText(/^Agents save here what they made\./).textContent;
  expect(hint()).toMatch(
    /corrections\. One file is a copy from the repository\. What you do with it changes nothing there\.$/,
  );
  const about = entry("ABOUT.md");
  expect(about.getByText(/^A copy of/).textContent).toBe(
    "A copy of docs/ABOUT.md in the repository",
  );
  expect(entry("fees.csv").queryByText(/copy/)).toBeNull();

  const stays = "The file docs/ABOUT.md in the repository stays as it is.";
  await press("New version of ABOUT.md");
  expect(about.getByText(/^It becomes version 3 of ABOUT\.md\./).textContent).toMatch(
    new RegExp(` ${stays}$`),
  );
  await press("Remove ABOUT.md");
  expect(
    about.getByText(
      `Remove ABOUT.md with all its 2 versions? Nobody can take that back. ${stays}`,
    ),
  ).toBeTruthy();

  // A version of a person is no copy. Those before it still are.
  const mine = aFile("ABOUT.md", { version: 3, kind: docs.kind, ...OF_PERSON });
  const versions = [mine, aResult("ABOUT.md", { version: 2, ...docs })];
  server.giveFiles("parking", [mine, aResult("plan.svg", { copy_of: "a.svg" }), aResult("b.md", docs)]);
  server.gives.set(`${FILES}/ABOUT.md`, versions);
  await tell({ what: "project", project_id: "parking" });
  expect(hint()).toMatch(/Some files are copies from the repository\. What you do with them/);
  expect(entry("ABOUT.md").queryByText(/^A copy of/)).toBeNull();
  await press("All versions of ABOUT.md");
  const listed = within(page().getByRole("list", { name: "Versions of ABOUT.md" }));
  const copies = listed.getAllByRole("listitem").map((one) => /copy of \S+/.exec(one.textContent));
  expect(copies.map((found) => found?.[0])).toEqual([undefined, "copy of docs/ABOUT.md"]);
});

test("a project without a result says who makes one", async () => {
  await open([aFile("fees.csv")]);
  expect(page().getByText(/^Agents save here what they made\./)).toBeTruthy();
  expect(page().getByText("No result yet.")).toBeTruthy();
  // There is nothing to find.
  expect(page().queryByRole("searchbox")).toBeNull();
});

test("results on a disk are listed, and the server hands none out", async () => {
  const archive = aResult("all.zip", { kind: "application/zip" });
  await open([aResult("fees.csv", { version: 2 }), archive], { files_at: "disk" });
  expect(page().getByText(/lie on a disk of the workers.*You open them there\.$/)).toBeTruthy();
  // The name is no download. The thread is still a link.
  const links = entry("fees.csv").getAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual(["Rates"]);
  expect(page().queryByRole("link", { name: /^Download/ })).toBeNull();
  expect(page().queryByRole("button", { name: /^New version/ })).toBeNull();

  server.gives.set(`${FILES}/fees.csv`, [
    aResult("fees.csv", { version: 2 }),
    aResult("fees.csv"),
  ]);
  await press("All versions of fees.csv");
  const versions = page().getByRole("list", { name: "Versions of fees.csv" });
  expect(versions.querySelector("a:not([href^='#/threads/'])")).toBeNull();
  expect(page().queryByRole("button", { name: /^Preview/ })).toBeNull();
  expect(versions.textContent).toMatch(/Version 2.*Version 1/);

  await press("Remove fees.csv");
  expect(
    page().getByText("Take fees.csv out of the list? The file stays on the disk."),
  ).toBeTruthy();
  await press("Take it out");
  expect(server.sent).toEqual([
    { method: "DELETE", path: `${FILES}/fees.csv`, body: undefined },
  ]);
});

test("a server that does not know the list yet is named", async () => {
  await open([]);
  cleanup();
  server.gives.delete(`${PROJECT}/results`);
  render(<App />);
  await join();
  expect(
    page().getByText(
      "The server is older than this page. The results stand here once it is as new.",
    ),
  ).toBeTruthy();
  expect(page().queryByRole("searchbox")).toBeNull();
});
