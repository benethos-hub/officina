import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type {
  RepositoryFile,
  RepositoryFolder,
  RepositoryPack,
  StatesToChoose,
} from "../api/repositoryPack";
import { App } from "../App";
import {
  Content,
  FakeServer,
  aPack,
  aPackAtWork,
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
const PACK = `${PROJECT}/repository-pack`;
const TOP = `${PACK}/folder`;
const COMMIT = "0123456789abcdef0123456789abcdef01234567";

function aFileOfPack(name: string, changes: Partial<RepositoryFile> = {}): RepositoryFile {
  return { name, kind: "text/plain", size: 2_300, link: false, ...changes };
}

function aFolder(changes: Partial<RepositoryFolder> = {}): RepositoryFolder {
  return {
    commit: COMMIT,
    committed_at: "2026-01-01T09:00:00Z",
    branch: "main",
    path: "",
    folders: [],
    files: [],
    more: 0,
    ...changes,
  };
}

/** A project with a repository, what the server says of its pack, and the top of the pack. */
function give(pack: RepositoryPack | null, top?: RepositoryFolder | null) {
  server.gives.set(PROJECT, aProject("parking", { repository: "parking" }));
  server.gives.set(PACK, pack);
  if (top !== undefined) server.gives.set(TOP, top);
}

async function open(address = "#/projects/parking/results/repository") {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function tabs() {
  const row = page().getByRole("navigation", { name: "Results of parking" });
  return within(row)
    .getAllByRole("link")
    .map((tab) => [tab.textContent, tab.getAttribute("aria-current")]);
}

function card() {
  return within(page().getByRole("region", { name: "What is shown" }));
}

function tree() {
  return within(page().getByRole("list", { name: "Files of the repository" }));
}

/** The names in a list of the tree, or the words of a note, without the folders in it. */
function rows(list = page().getByRole("list", { name: "Files of the repository" })) {
  return [...list.children].map((row) => {
    const name = row.querySelector(":scope > .treename, :scope > button > .treename");
    return (name ?? row).textContent;
  });
}

function state() {
  return page().getByRole("status").textContent;
}

async function press(name: string, where = page()) {
  fireEvent.click(where.getByRole("button", { name }));
  await settle();
}

test("a project without a repository has the row with the saved files alone", async () => {
  server.gives.set(PROJECT, aProject("parking"));
  server.giveFiles("parking", []);
  await open();
  expect(tabs()).toEqual([["Files", "page"]]);
  // The address of the repository shows the saved files there.
  expect(page().getByText("No result yet.")).toBeTruthy();
  expect(server.asked.some((path) => path.startsWith(PACK))).toBe(false);
});

test("a project with a repository has a tab for it beside the saved files", async () => {
  give(aPack(), aFolder());
  server.giveFiles("parking", []);
  await open("#/projects/parking/results");
  expect(tabs()).toEqual([
    ["Files", "page"],
    ["Repository", null],
  ]);
  expect(document.title).toBe("Results of parking - Officina");
  const tab = page().getByRole("link", { name: "Repository" });
  expect(tab.getAttribute("href")).toBe("#/projects/parking/results/repository");

  cleanup();
  await open();
  expect(tabs()).toEqual([
    ["Files", null],
    ["Repository", "page"],
  ]);
  expect(document.title).toBe("Repository of parking - Officina");
  // The tab of the project stays the one of the results.
  const pages = within(page().getByRole("navigation", { name: "Pages of parking" }));
  expect(pages.getByRole("link", { name: "Results" }).getAttribute("aria-current")).toBe("page");
});

test("the tab stands there also when the files lie on a disk of the workers", async () => {
  give(aPack(), aFolder());
  server.gives.set(PROJECT, aProject("parking", { repository: "parking", files_at: "disk" }));
  await open();
  expect(tabs()).toEqual([
    ["Files", null],
    ["Repository", "page"],
  ]);
  expect(server.asked).toContain(TOP);
});

test("the tab names the branch and the commit and shows the top of the pack", async () => {
  const files = [aFileOfPack("README.md", { kind: "text/markdown" }), aFileOfPack("setup.py")];
  give(aPack(), aFolder({ folders: ["docs", "src"], files }));
  await open();
  const shown = within(page().getByRole("region", { name: "What is shown" }));
  // The branch stands in the sentence and among the facts.
  expect(shown.getAllByText("main")).toHaveLength(2);
  expect(shown.getByText("0123456")).toBeTruthy();
  // The words say which state it is, since a pack does not follow its branch.
  expect(state()).toMatch(
    /^These are the files of the branch main as it was when a worker packed it, at .+\. What changed after that is not among them\. Pack the repository again to see it\.$/,
  );
  expect(page().getByRole("status").querySelector("time")?.dateTime).toBe(
    "2026-01-02T03:05:05Z",
  );
  expect(rows()).toEqual(["docs", "src", "README.md", "setup.py"]);
  expect(server.asked.filter((path) => path.startsWith(TOP))).toEqual([TOP]);
});

test("the packed state is taken along as one archive, while a pack is ready", async () => {
  give(aPack(), aFolder());
  await open();
  const all = card().getByRole("link", { name: "Download the repository" });
  expect(all.getAttribute("href")).toBe(`${PACK}/content?commit=${COMMIT}`);
  expect(all.hasAttribute("download")).toBe(true);

  server.gives.set(PACK, aPackAtWork());
  await tell({ what: "project", project_id: "parking" });
  expect(page().queryByRole("link", { name: "Download the repository" })).toBeNull();
});

test("a folder is asked for when a person opens it, with its path from the top", async () => {
  give(aPack(), aFolder({ folders: ["src"] }));
  server.gives.set(`${TOP}?path=src`, aFolder({ path: "src", folders: ["web app"] }));
  const inside = aFolder({ path: "src/web app", files: [aFileOfPack("app.py")] });
  server.gives.set(`${TOP}?path=src%2Fweb+app`, inside);
  await open();
  await press("src", tree());
  await press("web app", tree());
  expect(server.asked.filter((path) => path.startsWith(TOP))).toEqual([
    TOP,
    `${TOP}?path=src`,
    `${TOP}?path=src%2Fweb+app`,
  ]);
  const download = tree().getByRole("link", { name: "Download src/web app/app.py" });
  expect(download.getAttribute("href")).toBe(
    `${PACK}/file?path=src%2Fweb+app%2Fapp.py&commit=${COMMIT}`,
  );
  // A folder that was open is not asked for again.
  await press("src", tree());
  await press("src", tree());
  expect(server.asked.filter((path) => path.startsWith(TOP))).toHaveLength(3);
});

test("a file is looked at in the window that the other files use", async () => {
  give(aPack(), aFolder({ files: [aFileOfPack("setup.py")] }));
  server.gives.set(`${PACK}/file?path=setup.py&commit=${COMMIT}`, new Content("import os\n"));
  await open();
  await press("Preview setup.py");
  const dialog = screen.getByRole("dialog", { name: "Preview of setup.py" });
  expect(dialog.querySelector("pre")?.textContent).toBe("import os\n");
  // A file of a repository has no version.
  expect(dialog.querySelector(".caption .what")?.textContent).toBe("setup.pyText, 2.3 kB");
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a file whose kind nobody knows is tried as a text", async () => {
  const unknown = { kind: "application/octet-stream" };
  const files = [aFileOfPack("LICENSE", unknown), aFileOfPack("seed.bin", unknown)];
  give(aPack(), aFolder({ files }));
  server.gives.set(`${PACK}/file?path=LICENSE&commit=${COMMIT}`, new Content("Free to use."));
  server.gives.set(`${PACK}/file?path=seed.bin&commit=${COMMIT}`, new Content("a\0b"));
  await open();
  await press("Preview LICENSE");
  const text = screen.getByRole("dialog", { name: "Preview of LICENSE" });
  expect(text.querySelector("pre")?.textContent).toBe("Free to use.");
  fireEvent.keyDown(text, { key: "Escape" });

  await press("Preview seed.bin");
  const other = screen.getByRole("dialog", { name: "Preview of seed.bin" });
  expect(other.textContent).toContain("This page cannot show the file.");
});

test("a link and a large picture have no preview, and a link has no download", async () => {
  const files = [
    aFileOfPack("current", { kind: "application/octet-stream", size: 12, link: true }),
    aFileOfPack("map.png", { kind: "image/png", size: 20_000_001 }),
    aFileOfPack("plan.png", { kind: "image/png", size: 20_000_000 }),
    aFileOfPack("report.docx", {
      kind: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }),
  ];
  give(aPack(), aFolder({ files }));
  await open();
  const tools = (name: string) => {
    const row = tree().getByText(name).closest("li");
    if (row === null) throw new Error(`no file ${name}`);
    return [...row.querySelectorAll("a, button")].map((one) => one.textContent);
  };
  expect(tools("current")).toEqual([]);
  expect(tree().getByText("a link, which the pack does not hold")).toBeTruthy();
  expect(tools("map.png")).toEqual(["Download"]);
  expect(tools("plan.png")).toEqual(["Preview", "Download"]);
  expect(tools("report.docx")).toEqual(["Download"]);
});

test("the tree says what the server did not name, and that a folder is empty", async () => {
  give(aPack(), aFolder({ folders: ["many"] }));
  const many = aFolder({ path: "many", files: [aFileOfPack("a.txt")], more: 1200 });
  server.gives.set(`${TOP}?path=many`, many);
  await open();
  await press("many", tree());
  const inside = tree().getByRole("list", { name: "many" });
  expect(rows(inside)).toEqual([
    "a.txt",
    `and ${(1200).toLocaleString()} more, which this page does not name`,
  ]);

  cleanup();
  give(aPack(), aFolder());
  await open();
  expect(rows()).toEqual(["Nothing is in it."]);
});

test("a folder that the pack does not have says so", async () => {
  give(aPack(), aFolder({ folders: ["gone"] }));
  await open();
  await press("gone", tree());
  expect(rows(tree().getByRole("list", { name: "gone" }))).toEqual([
    "The pack has no such folder.",
  ]);
});

test("without a pack a person has the repository packed and sees how far it is", async () => {
  give(null);
  await open();
  expect(state()).toMatch(/^No worker has packed the repository yet\./);
  expect(page().queryByRole("list", { name: "Files of the repository" })).toBeNull();

  server.answers.set(PACK, { status: 202, body: aPackAtWork() });
  server.gives.set(PACK, aPackAtWork());
  await press("Pack the repository");
  expect(server.sent).toEqual([{ method: "POST", path: PACK, body: undefined }]);
  expect(state()).toMatch(/No worker has begun to pack it yet\.$/);
  expect(page().queryByRole("button", { name: /^Pack/ })).toBeNull();

  server.gives.set(PACK, aPackAtWork({ state: "packing" }));
  await tell({ what: "project", project_id: "parking" });
  expect(state()).toMatch(/^A worker began to pack the repository at /);

  server.gives.set(PACK, aPack());
  server.gives.set(TOP, aFolder({ files: [aFileOfPack("README.md")] }));
  await tell({ what: "project", project_id: "parking" });
  expect(tree().getByText("README.md")).toBeTruthy();
  expect(page().getByRole("button", { name: "Pack the repository again" })).toBeTruthy();
});

test("a pack that failed says why, and a person can ask again", async () => {
  const reason = "Nobody fetched the remote yet. The first run of a thread does that.";
  give(aPackAtWork({ state: "failed", reason }));
  await open();
  expect(state()).toMatch(/^Packing the repository failed at /);
  expect(state().endsWith(reason)).toBe(true);
  expect(page().getByRole("button", { name: "Pack the repository again" })).toBeTruthy();
});

test("a pack that is gone by now leaves a word in the place of the files", async () => {
  give(aPack(), null);
  await open();
  expect(rows()).toEqual([
    "No pack is ready any more. Pack the repository again to see its files.",
  ]);
});

test("a new pack begins the tree anew", async () => {
  give(aPack(), aFolder({ folders: ["src"] }));
  server.gives.set(`${TOP}?path=src`, aFolder({ path: "src", files: [aFileOfPack("app.py")] }));
  await open();
  await press("src", tree());
  expect(tree().getByText("app.py")).toBeTruthy();

  const newer = "89abcdef0123456789abcdef0123456789abcdef";
  server.gives.set(PACK, aPack({ commit: newer, changed_at: "2026-01-02T04:00:00Z" }));
  server.gives.set(TOP, aFolder({ commit: newer, folders: ["lib"] }));
  await tell({ what: "project", project_id: "parking" });
  expect(rows()).toEqual(["lib"]);
  expect(tree().queryByText("app.py")).toBeNull();
});

const OTHER = "89abcdef0123456789abcdef0123456789abcdef";

function theStates(changes: Partial<StatesToChoose> = {}): StatesToChoose {
  return {
    branches: [
      { name: "main", commit: COMMIT },
      { name: "team/next", commit: OTHER },
    ],
    more_branches: 0,
    tags: [{ name: "v1", commit: OTHER }],
    more_tags: 0,
    told_at: "2026-01-02T03:05:01Z",
    ...changes,
  };
}

function choice() {
  return card().getByLabelText<HTMLSelectElement>("State to pack");
}

/** What is picked, in the words that a person reads. */
function picked() {
  return choice().selectedOptions[0]?.textContent;
}

function pick(words: string) {
  const option = within(choice()).getByRole<HTMLOptionElement>("option", { name: words });
  fireEvent.change(choice(), { target: { value: option.value } });
}

test("a person chooses among the branches and the tags that a worker named", async () => {
  give(aPack({ states: theStates() }), aFolder());
  await open();
  expect(picked()).toBe("where a new thread starts");
  const named = (group: string) =>
    within(within(choice()).getByRole("group", { name: group }))
      .getAllByRole("option")
      .map((one) => one.textContent);
  expect(named("Branches")).toEqual(["main", "team/next"]);
  expect(named("Tags")).toEqual(["v1"]);
  const hint = card().getByText(/^The branches and the tags are those of/);
  expect(hint.querySelector("time")?.dateTime).toBe("2026-01-02T03:05:01Z");
  expect(hint.textContent).toMatch(/Each pack brings a new list\.$/);
  expect(choice().getAttribute("aria-describedby")).toBe(hint.id);
});

test("the list says how many names it lacks", async () => {
  const states = theStates({ tags: [], more_branches: 1200, more_tags: 1 });
  give(aPack({ states }), aFolder());
  await open();
  const many = (1200).toLocaleString();
  expect(
    card().getByText((text) =>
      text.includes(`It does not name ${many} more branches and 1 more tag.`),
    ),
  ).toBeTruthy();
  // A group without a name in it is not there.
  expect(within(choice()).queryByRole("group", { name: "Tags" })).toBeNull();
});

test("the tag that a person chose is packed, shown and taken along", async () => {
  give(aPack({ states: theStates() }), aFolder());
  await open();
  pick("v1");
  // The download stays the one of the state that is shown, and the card says so.
  expect(card().getByText(/^The download gives the state that is shown\./)).toBeTruthy();
  expect(card().getByRole("link").getAttribute("href")).toContain(COMMIT);
  const wanted = { kind: "tag", name: "v1" } as const;
  const atWork = aPackAtWork({ wanted, states: theStates() });
  server.answers.set(PACK, { status: 202, body: atWork });
  server.gives.set(PACK, atWork);
  await press("Pack this state");
  expect(server.sent).toEqual([{ method: "POST", path: PACK, body: wanted }]);
  expect(state()).toMatch(/^The tag v1 of the repository was asked for at /);
  expect(card().queryByRole("combobox")).toBeNull();

  server.gives.set(PACK, aPackAtWork({ ...atWork, state: "packing" }));
  await tell({ what: "project", project_id: "parking" });
  expect(state()).toMatch(/^A worker began to pack the tag v1 of the repository at /);

  server.gives.set(PACK, aPack({ wanted, states: theStates(), commit: OTHER, branch: null }));
  server.gives.set(TOP, aFolder({ commit: OTHER, branch: null }));
  await tell({ what: "project", project_id: "parking" });
  expect(state()).toMatch(/^These are the files of the tag v1 as it was when a worker packed it/);
  // It stands in the sentence, among the facts and in the choice.
  expect(card().getAllByText("v1")).toHaveLength(3);
  expect(card().queryByText("Branch")).toBeNull();
  expect(card().getByRole("link").getAttribute("href")).toContain(OTHER);
  expect(picked()).toBe("v1");
  expect(card().queryByText(/^The download gives/)).toBeNull();
  expect(card().getByRole("button", { name: "Pack the repository again" })).toBeTruthy();

  // The start of a new thread is one choice away.
  pick("where a new thread starts");
  await press("Pack this state");
  expect(server.sent.at(-1)).toEqual({ method: "POST", path: PACK, body: undefined });
});

test("a branch and a tag of one name are two choices", async () => {
  const states = theStates({ tags: [{ name: "team/next", commit: COMMIT }] });
  give(aPack({ states }), aFolder());
  server.answers.set(PACK, { status: 202, body: aPackAtWork() });
  await open();
  const [branch, tag] = within(choice()).getAllByRole<HTMLOptionElement>("option", {
    name: "team/next",
  });
  for (const [option, kind] of [[branch, "branch"], [tag, "tag"]] as const) {
    fireEvent.change(choice(), { target: { value: option?.value } });
    await press("Pack this state");
    expect(server.sent.at(-1)?.body).toEqual({ kind, name: "team/next" });
  }
});

test("a person names a commit by its hash", async () => {
  give(null);
  server.answers.set(PACK, { status: 202, body: aPackAtWork() });
  await open();
  expect(card().getByText(/stand here once a worker has packed the repository\.$/)).toBeTruthy();
  expect(card().queryByLabelText("Hash of the commit")).toBeNull();
  pick("a commit by its hash");
  const hash = card().getByLabelText<HTMLInputElement>("Hash of the commit");
  for (const [words, fits] of [
    ["", false],
    ["89abcd", false],
    ["main", false],
    [" 89ABCDE ", true],
    [OTHER, true],
  ] as const) {
    fireEvent.change(hash, { target: { value: words } });
    expect(hash.validity.valid).toBe(fits);
  }
  await press("Pack this state");
  expect(server.sent).toEqual([
    { method: "POST", path: PACK, body: { kind: "commit", name: OTHER } },
  ]);
});

test("a commit that was packed does not get older", async () => {
  const wanted = { kind: "commit", name: "89abcde" } as const;
  give(aPack({ wanted, commit: OTHER, branch: null }), aFolder());
  server.gives.set(
    PROJECT,
    aProject("parking", {
      repository: "parking",
      remote: "https://git.example.org/parking.git",
    }),
  );
  await open();
  expect(state()).toMatch(
    /^These are the files of the commit 89abcde, which a worker packed at [^.]+\.$/,
  );
  expect(card().queryByText(/The remote can be newer/)).toBeNull();
  expect(card().getByLabelText<HTMLInputElement>("Hash of the commit").value).toBe("89abcde");
  expect(card().getByRole("button", { name: "Pack the repository again" })).toBeTruthy();
});

test("a state that is gone is no choice any more, and the page says why", async () => {
  const reason = "The repository parking has no tag v1 any more.";
  const wanted = { kind: "tag", name: "v1" } as const;
  const states = theStates({ tags: [] });
  give(aPackAtWork({ state: "failed", reason, wanted, states }));
  await open();
  expect(state()).toMatch(/^Packing the tag v1 of the repository failed at /);
  expect(state().endsWith(reason)).toBe(true);
  expect(picked()).toBe("where a new thread starts");
});

test("the server says why it does not pack a state", async () => {
  give(aPack({ states: theStates() }), aFolder());
  const detail = "The repository is being packed in another state.";
  server.answers.set(PACK, { status: 409, body: { detail } });
  await open();
  pick("main");
  await press("Pack this state");
  expect(card().getByRole("alert").textContent).toBe(detail);
  // The choice stays for the next try.
  expect(picked()).toBe("main");
});
