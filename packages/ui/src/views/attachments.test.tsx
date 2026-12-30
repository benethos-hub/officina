import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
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
const DOCS = { name: "docs", address: "https://docs.example.org/guide", inside: false };
const FILES = `${PROJECT}/files`;

const ADDRESS = "#/projects/parking/attachments";

async function open(files: ProjectFile[], project: Partial<Project> = {}, address = ADDRESS) {
  server.gives.set(PROJECT, aProject("parking", project));
  server.gives.set(FILES, files);
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

/** The parts of the page as the bar names them, the one that shows with a star. */
function parts() {
  return within(page().getByRole("navigation", { name: "Attachments of parking" }))
    .getAllByRole("link")
    .map((one) => `${one.textContent}${one.getAttribute("aria-current") === null ? "" : "*"}`);
}

/** Follow the link in the bar to a part of the page. */
async function show(part: string) {
  const links = within(page().getByRole("navigation", { name: "Attachments of parking" }));
  const link = links.getByRole("link", { name: new RegExp(`^${part}`) });
  act(() => {
    window.location.hash = link.getAttribute("href") ?? "";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  await settle();
}

function find(value: string) {
  const field = page().getByRole("searchbox", { name: "Find an attachment" });
  fireEvent.change(field, { target: { value } });
}

/** The names in one part of the page. A part without a row has no list. */
function names(part: string) {
  const list = page().queryByRole("list", { name: part });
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

test("the attachments are a page of the project that shows one of three parts", async () => {
  await open([]);
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  const tab = page().getByRole("link", { name: "Attachments" });
  expect(tab.getAttribute("aria-current")).toBe("page");
  expect(tab.getAttribute("href")).toBe(ADDRESS);
  expect(document.title).toBe("Attachments of parking - agent-xt");
  // The bar is there when nothing is attached yet.
  expect(page().getByRole("searchbox", { name: "Find an attachment" })).toBeTruthy();
  expect(parts()).toEqual(["Files 0*", "Links 0", "Folders 0"]);
  // Each part says what belongs there, and has the one button that adds to it.
  const said = {
    Files: /read these files and change none of them/,
    Links: /reads a page by its name and is not told the address/,
    Folders: /They write nothing there\./,
  };
  const adds = () => page().getAllByRole("button", { name: /^Add a / });
  for (const [part, words] of Object.entries(said)) {
    await show(part);
    const one = part.toLowerCase().slice(0, -1);
    expect(page().getByText(words)).toBeTruthy();
    expect(page().getByText(`No ${one} yet.`)).toBeTruthy();
    expect(adds().map((button) => button.textContent)).toEqual([`Add a ${one}`]);
    // The page has one address in the tabs, whatever it shows.
    expect(tab.getAttribute("aria-current")).toBe("page");
  }
});

test("each part has an address of its own", async () => {
  const project = { links: [DOCS], folders: ["plans", "contracts"] };
  await open([aFile("fees.csv")], project, `${ADDRESS}/links`);
  expect(parts()).toEqual(["Files 1", "Links 1*", "Folders 2"]);
  expect(names("Links")).toEqual(["docs"]);
  expect(page().queryByRole("list", { name: "Files" })).toBeNull();
  const bar = within(page().getByRole("navigation", { name: "Attachments of parking" }));
  const ways = bar.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(ways).toEqual([ADDRESS, `${ADDRESS}/links`, `${ADDRESS}/folders`]);
  await show("Folders");
  expect(window.location.hash).toBe(`${ADDRESS}/folders`);
  expect(names("Folders")).toEqual(["plans", "contracts"]);
  expect(page().queryByRole("list", { name: "Links" })).toBeNull();
});

test("the number at the tab counts files, links and folders", async () => {
  const report = aFile("report.docx", { run_id: "r" });
  await open([aFile("fees.csv"), report], { links: [DOCS], folders: ["plans", "contracts"] });
  expect(page().getByRole("link", { name: "Attachments 4" })).toBeTruthy();
  expect(parts()).toEqual(["Files 1*", "Links 1", "Folders 2"]);
});

test("a search counts in every part, so that a person sees where the hits are", async () => {
  const links = [DOCS, { name: "Plan-2026", address: "https://pages.example.org/", inside: false }];
  await open([aFile("fees.csv"), aFile("floor-plan.png")], {
    links,
    folders: ["plans", "contracts"],
  });
  find(" plan ");
  expect(parts()).toEqual(["Files 1*", "Links 1", "Folders 1"]);
  expect(names("Files")).toEqual(["floor-plan.png"]);
  // The number at the tab is that of all.
  expect(page().getByRole("link", { name: "Attachments 6" })).toBeTruthy();
  // The words stay when a person looks at another part.
  await show("Folders");
  expect(page().getByRole<HTMLInputElement>("searchbox").value).toBe(" plan ");
  expect(names("Folders")).toEqual(["plans"]);
  // A link is found by its address too.
  find("guide docs.example");
  expect(parts()).toEqual(["Files 0", "Links 1", "Folders 0*"]);
  expect(page().getByText("No folder fits.")).toBeTruthy();
  await show("Links");
  expect(names("Links")).toEqual(["docs"]);
  find("nothing");
  expect(page().getByText("No link fits.")).toBeTruthy();
  await show("Files");
  expect(page().getByText("No file fits.")).toBeTruthy();
  find("");
  expect(names("Files")).toEqual(["fees.csv", "floor-plan.png"]);
});

test("a search leaves a form that is open where it is, and another part closes it", async () => {
  await open([aFile("fees.csv")], { folders: ["plans"] }, `${ADDRESS}/folders`);
  await press("Add a folder");
  const button = page().getByRole("button", { name: "Add a folder" });
  expect(button.getAttribute("aria-expanded")).toBe("true");
  const field = () => page().queryByLabelText<HTMLInputElement>("Name");
  expect(document.activeElement).toBe(field());
  fireEvent.change(page().getByLabelText("Name"), { target: { value: "contracts" } });
  find("fees");
  expect(field()?.value).toBe("contracts");
  // The form stands in the place of the words that nothing fits.
  expect(page().queryByText("No folder fits.")).toBeNull();
  await press("Cancel");
  expect(page().getByText("No folder fits.")).toBeTruthy();
  await press("Add a folder");
  await show("Links");
  expect(field()).toBeNull();
  await show("Folders");
  expect(field()).toBeNull();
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
  });
  const where = page().getByText(/lie on a disk of the workers/);
  const results = within(where).getByRole("link", { name: "results" });
  expect(results.getAttribute("href")).toBe("#/projects/parking/results");
  expect(page().queryByRole("button", { name: "Add a file" })).toBeNull();
  expect(page().queryByRole("list", { name: "Files" })).toBeNull();
  expect(page().queryByText("No file yet.")).toBeNull();
  // Nobody knows how many files a person put there.
  expect(parts()).toEqual(["Files*", "Links 0", "Folders 0"]);
  // Links and folders are there as in every project.
  await show("Links");
  expect(page().getByRole("button", { name: "Add a link" })).toBeTruthy();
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
  fireEvent.change(page().getByLabelText("Name in the project"), {
    target: { value: "report-of-2025.docx" },
  });
  expect(page().queryByRole("alert")).toBeNull();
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
  server.gives.set(FILES, [aFile("fees.csv")]);
  window.location.hash = ADDRESS;
  render(<App />);
  await join();
  expect(page().getByRole("button", { name: "Add a file" })).toBeTruthy();
  expect(entry("fees.csv").getByRole("link", { name: "fees.csv" })).toBeTruthy();
  expect(parts()).toEqual(["Files 1*", "Links 0", "Folders 0"]);
});
