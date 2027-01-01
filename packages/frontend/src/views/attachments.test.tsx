import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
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
const DOCS = { name: "docs", address: "https://docs.example.org/guide", inside: false };
const FILES = `${PROJECT}/files`;

const ADDRESS = "#/projects/parking/attachments";

async function open(files: ProjectFile[], project: Partial<Project> = {}, address = ADDRESS) {
  server.gives.set(PROJECT, aProject("parking", project));
  server.giveFiles("parking", files);
  window.location.hash = address;
  render(<App />);
  await join();
}

/** What the server finds when it is asked for some of so many files of a person. */
function finds(asked: string, files: ProjectFile[], total: number) {
  server.gives.set(`${PROJECT}/attachments?${asked}`, aFilePage(files, { total }));
}

function page() {
  return within(screen.getByRole("main"));
}

/** The third row of tabs. */
function row() {
  return within(page().getByRole("navigation", { name: "Attachments of parking" }));
}

/** The tabs of that row with their numbers, the open one with a star. */
function tabs() {
  return row()
    .getAllByRole("link")
    .map((one) => `${one.textContent}${one.getAttribute("aria-current") === null ? "" : "*"}`);
}

/** Follow a link of the page. */
async function follow(link: HTMLElement) {
  act(() => {
    window.location.hash = link.getAttribute("href") ?? "";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  await settle();
}

/** Open one of the three pages by its tab. */
async function show(tab: string) {
  await follow(row().getByRole("link", { name: new RegExp(`^${tab}`) }));
}

/** The words of the search, or nothing when there is none. */
const search = () => page().queryByRole<HTMLInputElement>("searchbox");

async function find(value: string) {
  fireEvent.change(page().getByRole("searchbox"), { target: { value } });
  await settle();
}

/** The choices at the end of the bar, each with what it offers. */
function choices() {
  const all = page().queryAllByRole<HTMLSelectElement>("combobox");
  return all.map((one) => [...one.options].map((option) => option.textContent));
}

async function choose(what: string, value: string) {
  fireEvent.change(page().getByRole("combobox", { name: what }), { target: { value } });
  await settle();
}

/** The line that stands in the place of the rows. */
const none = () => screen.getByRole("main").querySelector(".none");

/** The names on one of the three pages. A page without a row has no list. */
function names(tab: string) {
  const list = page().queryByRole("list", { name: tab });
  if (list === null) return [];
  const rows = within(list).getAllByRole("listitem");
  return rows.map((row) => row.querySelector(".what")?.firstChild?.textContent);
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

test("files, links and folders are three pages in a row of tabs of their own", async () => {
  await open([]);
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  const tab = page().getByRole("link", { name: "Attachments" });
  expect(tab.getAttribute("href")).toBe(ADDRESS);
  // The row stands right below the one with the attachments, and each tab has a sign.
  const rows = [...document.querySelectorAll(".pagehead .tabs")];
  expect(rows.map((one) => one.getAttribute("aria-label"))).toEqual([
    "Pages of parking",
    "Context of parking",
    "Attachments of parking",
  ]);
  const signs = [...(rows[2]?.querySelectorAll("svg") ?? [])].map((one) => one.dataset.icon);
  expect(signs).toEqual(["files", "link", "folder"]);
  // Each page says what belongs there, and has the one button that adds to it.
  const said = {
    Files: /read these files and change none of them/,
    Links: /such as the text of a page or the files of a public Git repository\./,
    Folders: /They write nothing there\./,
  };
  const adds = () => page().getAllByRole("button", { name: /^Add a / });
  for (const [name, words] of Object.entries(said)) {
    await show(name);
    const one = name.toLowerCase().slice(0, -1);
    expect(page().getByText(words)).toBeTruthy();
    expect(none()?.textContent).toBe(`No ${one} yet.`);
    expect(adds().map((button) => button.textContent)).toEqual([`Add a ${one}`]);
    // There is nothing to find.
    expect(search()).toBeNull();
    expect(document.title).toBe(`${name} of parking - Officina`);
    // They all belong to the attachments.
    expect(tab.getAttribute("aria-current")).toBe("page");
  }
});

test("each of the three pages has an address of its own", async () => {
  const project = { links: [DOCS], folders: ["plans", "contracts"] };
  await open([aFile("fees.csv")], project, `${ADDRESS}/links`);
  expect(tabs()).toEqual(["Files 1", "Links 1*", "Folders 2"]);
  expect(names("Links")).toEqual(["docs"]);
  expect(page().queryByRole("list", { name: "Files" })).toBeNull();
  const ways = row().getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(ways).toEqual([ADDRESS, `${ADDRESS}/links`, `${ADDRESS}/folders`]);
  await show("Folders");
  expect(window.location.hash).toBe(`${ADDRESS}/folders`);
  expect(names("Folders")).toEqual(["plans", "contracts"]);
  expect(page().queryByRole("list", { name: "Links" })).toBeNull();
  // The title says which page it is, as on the way to every other page.
  const title = page().getByRole("heading", { level: 1 });
  expect(title.getAttribute("aria-label")).toBe("Folders of parking");
  expect(document.activeElement).toBe(title);
});

test("the number at the tab counts files, links and folders", async () => {
  const report = aFile("report.docx", { run_id: "r" });
  await open([aFile("fees.csv"), report], { links: [DOCS], folders: ["plans", "contracts"] });
  expect(page().getByRole("link", { name: "Attachments 4" })).toBeTruthy();
  expect(tabs()).toEqual(["Files 1*", "Links 1", "Folders 2"]);
});

const PLAN = { name: "Plan-2026", address: "https://pages.example.org/", inside: false };

test("each page finds in its own list, and the words go along to the next one", async () => {
  finds("text=plan", [aFile("floor-plan.png")], 2);
  await open([aFile("fees.csv"), aFile("floor-plan.png")], {
    links: [DOCS, PLAN],
    folders: ["plans", "contracts"],
  });
  expect(search()?.getAttribute("aria-label")).toBe("Find a file");
  await find(" plan ");
  expect(names("Files")).toEqual(["floor-plan.png"]);
  await show("Folders");
  expect(search()?.getAttribute("aria-label")).toBe("Find a folder");
  expect(search()?.value).toBe(" plan ");
  expect(names("Folders")).toEqual(["plans"]);
  await show("Links");
  expect(search()?.getAttribute("aria-label")).toBe("Find a link");
  expect(names("Links")).toEqual(["Plan-2026"]);
  // A link is found by its address too.
  await find("guide docs.example");
  expect(names("Links")).toEqual(["docs"]);
  // The numbers at the tabs are those of all, whatever a person looks for.
  expect(tabs()).toEqual(["Files 2", "Links 2*", "Folders 2"]);
  expect(page().getByRole("link", { name: "Attachments 6" })).toBeTruthy();
});

test("an empty page says what fits on the other two and leads there", async () => {
  const files = [aFile("fees.csv"), aFile("plan.png")];
  for (const words of ["nothing", "docs", "example", "plann", "plan-2026"]) {
    finds(`text=${words}`, [], 2);
  }
  finds("text=.", files, 2);
  await open(files, {
    links: [DOCS, PLAN],
    folders: ["plans", "planning"],
  });
  const says = async (words: string) => {
    await find(words);
    return none()?.textContent;
  };
  expect(await says("nothing")).toBe("No file fits.");
  expect(await says("docs")).toBe("No file fits. 1 link does.");
  expect(await says("example")).toBe("No file fits. 2 links do.");
  await show("Links");
  expect(await says("plan")).toBeUndefined();
  expect(await says("plann")).toBe("No link fits. 1 folder does.");
  await show("Folders");
  expect(await says("plan-2026")).toBe("No folder fits. 1 link does.");
  expect(await says(".")).toBe("No folder fits. 2 files and 2 links do.");
  const ways = within(none() as HTMLElement).getAllByRole("link");
  expect(ways.map((way) => way.getAttribute("href"))).toEqual([ADDRESS, `${ADDRESS}/links`]);
  await follow(within(none() as HTMLElement).getByRole("link", { name: "2 links" }));
  expect(names("Links")).toEqual(["docs", "Plan-2026"]);
  // The link is gone with its page. A person goes on from the title.
  expect(document.activeElement).toBe(page().getByRole("heading", { level: 1 }));
});

test("a page that holds nothing says so, whatever a person looks for elsewhere", async () => {
  finds("text=plans", [], 1);
  await open([aFile("fees.csv")], { folders: ["plans"] });
  await find("plans");
  await show("Links");
  expect(none()?.textContent).toBe("No link yet.");
  expect(search()).toBeNull();
  await show("Files");
  expect(search()?.value).toBe("plans");
});

test("a search leaves a form that is open where it is, and another page closes it", async () => {
  finds("text=fees", [aFile("fees.csv")], 1);
  await open([aFile("fees.csv")], { folders: ["plans"] }, `${ADDRESS}/folders`);
  await press("Add a folder");
  const button = page().getByRole("button", { name: "Add a folder" });
  expect(button.getAttribute("aria-expanded")).toBe("true");
  const field = () => page().queryByLabelText<HTMLInputElement>("Name");
  expect(document.activeElement).toBe(field());
  fireEvent.change(page().getByLabelText("Name"), { target: { value: "contracts" } });
  await find("fees");
  expect(field()?.value).toBe("contracts");
  // The form stands in the place of the words that nothing fits.
  expect(none()).toBeNull();
  await press("Cancel");
  expect(none()?.textContent).toBe("No folder fits. 1 file does.");
  await press("Add a folder");
  await show("Links");
  expect(field()).toBeNull();
  await show("Folders");
  expect(field()).toBeNull();
});

test("a person picks the kind of the files and their order", async () => {
  const [plan, fees, rules] = [aFile("plan.png"), aFile("fees.csv"), aFile("rules.docx")];
  await open([plan, fees, rules], { links: [DOCS], folders: ["plans"] });
  // The newest stand first, and the server needs no word for that.
  expect(server.asked).toContain(`${PROJECT}/attachments?most=20`);
  expect(choices()).toEqual([
    [
      "All kinds (3)",
      "Pictures (1)",
      "Documents (1)",
      "Tables (1)",
      "Text and code (0)",
      "Others (0)",
    ],
    ["Newest first", "By name"],
  ]);
  finds("order=name", [fees, plan, rules], 3);
  await choose("Order", "name");
  expect(names("Files")).toEqual(["fees.csv", "plan.png", "rules.docx"]);
  finds("group=picture&order=name", [plan], 3);
  await choose("Kind", "picture");
  expect(names("Files")).toEqual(["plan.png"]);
  // Under words each kind counts what fits them.
  finds("text=fees&group=picture&order=name", [], 3);
  const { by_group } = aFilePage([fees]);
  const path = `${PROJECT}/attachments?text=fees&group=picture&order=name`;
  server.gives.set(path, aFilePage([], { total: 3, by_group }));
  await find("fees");
  expect(none()?.textContent).toBe("No file fits.");
  expect(choices()[0]?.slice(0, 4)).toEqual([
    "All kinds (1)",
    "Pictures (0)",
    "Documents (0)",
    "Tables (1)",
  ]);
  expect(tabs()).toEqual(["Files 3*", "Links 1", "Folders 1"]);
  // They belong to the files. The words go along alone, and the files begin anew.
  await show("Links");
  expect(choices()).toEqual([]);
  finds("text=fees", [fees], 3);
  await show("Files");
  expect(search()?.value).toBe("fees");
  expect(names("Files")).toEqual(["fees.csv"]);
});

test("a kind without a file says nothing of the other two pages", async () => {
  await open([aFile("fees.csv")], { links: [DOCS], folders: ["plans"] });
  finds("group=picture", [], 1);
  await choose("Kind", "picture");
  // Nobody looks for words, so nothing fits there either.
  expect(none()?.textContent).toBe("No file fits.");
});

test("many files come in parts, and the tab says how many there are", async () => {
  const some = (count: number, end = "csv") =>
    Array.from({ length: count }, (_, at) => aFile(`fees-${String(count - at)}.${end}`));
  const rest = () =>
    page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  await open(some(45));
  expect(entries()).toHaveLength(20);
  expect(rest()).toBe("20 of 45Show more");
  expect(tabs()[0]).toBe("Files 45*");
  await press("Show more");
  expect(rest()).toBe("40 of 45Show more");
  // A new one takes no other away.
  server.giveFiles("parking", some(46));
  await tell({ what: "project", project_id: "parking" });
  expect(rest()).toBe("41 of 46Show more");
  expect(names("Files").at(-1)).toBe("fees-6.csv");
  finds("group=table", some(46), 46);
  await choose("Kind", "table");
  expect(rest()).toBe("20 of 46Show more");
});

test("a late answer to a form closes no form of another page", async () => {
  await open([], { links: [DOCS], folders: ["plans"] }, `${ADDRESS}/links`);
  let answer = () => {};
  const quick = globalThis.fetch;
  vi.stubGlobal("fetch", async (path: string, request?: RequestInit) => {
    if (request?.method === "POST") await new Promise<void>((resolve) => (answer = resolve));
    return quick(path, request);
  });
  await press("Add a link");
  fireEvent.change(page().getByLabelText("Name"), { target: { value: "wiki" } });
  fireEvent.change(page().getByLabelText("Address"), {
    target: { value: "https://wiki.example.org/" },
  });
  await press("Add the link");
  await show("Folders");
  await press("Add a folder");
  fireEvent.change(page().getByLabelText("Name"), { target: { value: "contracts" } });
  answer();
  await settle();
  expect(sent()).toEqual([`POST ${PROJECT}/links`]);
  expect(page().getByLabelText<HTMLInputElement>("Name").value).toBe("contracts");
});

test("what the server refused on one page stands on that page alone", async () => {
  await open([aFile("fees.csv")], { links: [DOCS], folders: ["plans"] }, `${ADDRESS}/links`);
  const refused = { status: 409, body: { detail: "The project has no link docs." } };
  server.answers.set(`${PROJECT}/links/docs`, refused);
  await press("Remove the link docs");
  await press("Remove the link");
  expect(page().getByRole("alert").textContent).toBe("The project has no link docs.");
  for (const other of ["Files", "Folders", "Links"]) {
    await show(other);
    expect(page().queryByRole("alert")).toBeNull();
    expect(page().queryByText(/^Remove the link docs/)).toBeNull();
  }
});

test("a file that a person gave shows its size and its kind, and its name saves it", async () => {
  await open([
    aFile("fees.csv", { version: 3, size: 48_600 }),
    aFile("report.docx", { run_id: "r", thread_id: "t", thread: "Weekend rates" }),
  ]);
  // What an agent saved is on the page for that.
  expect(entries()).toHaveLength(1);
  const fees = entry("fees.csv");
  const name = fees.getByRole("link");
  expect(name.getAttribute("href")).toBe(`${FILES}/fees.csv/content?version=3`);
  expect(name.hasAttribute("download")).toBe(true);
  expect(fees.getByText("49 kB")).toBeTruthy();
  await press("Preview fees.csv");
  const dialog = within(screen.getByRole("dialog", { name: "Preview of fees.csv" }));
  expect(dialog.getByText("CSV table, 49 kB, version 3")).toBeTruthy();
  fireEvent.click(dialog.getByRole("button", { name: "Close" }));
  // It is from a person alone, so nobody has to say who saved it.
  expect(fees.getByText(/^Version 3, CSV table, saved/).textContent).not.toMatch(/ by /);

  server.gives.set(`${FILES}/fees.csv`, [aFile("fees.csv", { version: 3 })]);
  await press("All versions of fees.csv");
  const versions = page().getByRole("list", { name: "Versions of fees.csv" });
  expect(versions.textContent).not.toMatch(/ by /);
});

test("a file of a person is saved under a name that the server takes", async () => {
  await open([aFile("my-fees.csv", { version: 4 })]);
  expect(page().queryByRole("form", { name: "A new file" })).toBeNull();
  await press("Add a file");
  const form = () => within(page().getByRole("form", { name: "A new file" }));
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
    { method: "POST", path: `${FILES}/my-fees.csv?belongs_to=attachments`, body: file },
  ]);
  // The form closes, and the list follows the change that the server tells.
  expect(page().queryByRole("form", { name: "A new file" })).toBeNull();
  server.giveFiles("parking", [aFile("my-fees.csv", { version: 5 })]);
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
  fireEvent.submit(page().getByRole("form", { name: "A new file" }));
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
  expect(sent()).toEqual([`POST ${FILES}/film.mp4?belongs_to=attachments`]);
});

test("the form says why the server refused a file and stays open", async () => {
  await open([]);
  server.answers.set(`${FILES}/notes.txt?belongs_to=attachments`, {
    status: 409,
    body: { detail: "The files of the project are too large together." },
  });
  await press("Add a file");
  await pick(new File(["x"], "notes.txt"));
  await press("Save the file");
  const form = within(page().getByRole("form", { name: "A new file" }));
  expect(form.getByRole("alert").textContent).toBe(
    "The files of the project are too large together.",
  );
  await press("Cancel");
  expect(page().queryByRole("form", { name: "A new file" })).toBeNull();
});

test("a project with its files on a disk takes none, and the page says where they lie", async () => {
  await open([aFile("fees.csv", { run_id: "r", thread_id: "t", thread: "Rates" })], {
    files_at: "disk",
    links: [DOCS],
  });
  const where = page().getByText(/lie on a disk of the workers/);
  const results = within(where).getByRole("link", { name: "results" });
  expect(results.getAttribute("href")).toBe("#/projects/parking/results");
  expect(page().queryByRole("button", { name: "Add a file" })).toBeNull();
  expect(page().queryByRole("list", { name: "Files" })).toBeNull();
  expect(page().queryByText("No file yet.")).toBeNull();
  // Nobody knows how many files a person put there, and which of them fit.
  expect(tabs()).toEqual(["Files*", "Links 1", "Folders"]);
  expect(search()).toBeNull();
  // Links and folders are there as in every project.
  await show("Links");
  expect(page().getByRole("button", { name: "Add a link" })).toBeTruthy();
  await find("fees");
  expect(none()?.textContent).toBe("No link fits.");
  // The server is not asked for them.
  expect(server.asked.filter((path) => path.includes("text="))).toEqual([]);
});

test("a new version of a file goes to the files of a person", async () => {
  await open([aFile("fees.csv")]);
  await press("New version of fees.csv");
  await pick(new File(["x"], "fees-of-2027.csv"));
  await press("Save the version");
  expect(sent()).toEqual([`POST ${FILES}/fees.csv?belongs_to=attachments`]);
});

test("a name that a result has is refused before it is sent", async () => {
  await open([aFile("report.docx", { run_id: "r", thread_id: "t", thread: "Rates" })]);
  await press("Add a file");
  await pick(new File(["x"], "report.docx"));
  expect(page().getByRole("alert").textContent).toMatch(
    /^A result has this name\. .* on the page Results\.$/,
  );
  expect(page().queryByText(/becomes its version/)).toBeNull();
  expect(page().getByRole("button", { name: "Save the file" })).toHaveProperty(
    "disabled",
    true,
  );
  const name = (value: string) => {
    fireEvent.change(page().getByLabelText("Name in the project"), { target: { value } });
  };
  // What is known of one name says nothing of the next one, also before the answer to it.
  name("report-of-2025.docx");
  expect(page().queryByRole("alert")).toBeNull();
  await settle();
  expect(page().queryByRole("alert")).toBeNull();
  // The server is asked for names alone that it would take.
  server.asked.length = 0;
  name("report");
  name("report of 2025.docx");
  await settle();
  expect(server.asked).toEqual([]);
  name("report-of-2025.docx");
  await press("Save the file");
  expect(sent()).toEqual([`POST ${FILES}/report-of-2025.docx?belongs_to=attachments`]);
});

test("a file is removed after a question", async () => {
  await open([aFile("fees.csv", { version: 3 })]);
  await press("Remove fees.csv");
  expect(page().getByText(/^Remove fees\.csv with all its 3 versions\?/)).toBeTruthy();
  await press("Remove the file");
  expect(sent()).toEqual([`DELETE ${FILES}/fees.csv`]);
});

test("the address of the page of the files still leads here", async () => {
  await open([aFile("fees.csv")]);
  cleanup();
  window.location.hash = "#/projects/parking/files";
  render(<App />);
  await join();
  expect(names("Files")).toEqual(["fees.csv"]);
});

test("a server that knows less than the page shows what it knows", async () => {
  const older = aProject("parking");
  delete older.files_at;
  delete older.links;
  delete older.folders;
  server.gives.set(PROJECT, older);
  server.giveFiles("parking", [aFile("fees.csv")]);
  window.location.hash = ADDRESS;
  render(<App />);
  await join();
  expect(page().getByRole("button", { name: "Add a file" })).toBeTruthy();
  expect(entry("fees.csv").getByRole("link", { name: "fees.csv" })).toBeTruthy();
  expect(tabs()).toEqual(["Files 1*", "Links", "Folders"]);
});

test("a server that does not know the list yet is named", async () => {
  await open([]);
  cleanup();
  server.gives.delete(`${PROJECT}/attachments`);
  render(<App />);
  await join();
  expect(none()?.textContent).toBe(
    "The server is older than this page. The files stand here once it is as new.",
  );
  expect(search()).toBeNull();
});

test("an attachment that the coordinator saved says so and leads to its run", async () => {
  const fromPerson = aFile("fees.csv");
  const fromCoordinator = aFile("rules.md", {
    kind: "text/markdown",
    belongs_to: "attachments",
    by_coordinator: true,
    run_id: "talk-3",
    thread_id: "talk",
    thread: "Console",
  });
  await open([fromPerson, fromCoordinator]);
  const rules = within(page().getByText("rules.md").closest("li") as HTMLElement);
  expect(rules.getByText(/by the coordinator in/)).toBeTruthy();
  expect(rules.getByRole("link", { name: "a run" }).getAttribute("href")).toBe("#/runs/talk-3");
  const fees = within(page().getByText("fees.csv").closest("li") as HTMLElement);
  expect(fees.queryByText(/ by /)).toBeNull();
});
