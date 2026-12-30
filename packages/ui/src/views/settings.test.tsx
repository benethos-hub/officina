import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project } from "../api/types";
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

const PATH = "/api/projects/parking";

function giveProject(changes: Partial<Project> = {}) {
  server.gives.set(PATH, aProject("parking", changes));
}

async function open() {
  window.location.hash = "#/projects/parking/settings";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function card(title: string) {
  return within(page().getByRole("region", { name: title }));
}

function fill(label: string, value: string) {
  // A card can have the name of its field.
  const [field] = page()
    .getAllByLabelText(label)
    .filter((one) => one.matches("input, textarea, select"));
  if (field === undefined) throw new Error(`no field ${label}`);
  fireEvent.change(field, { target: { value } });
}

async function press(name: string, where = page()) {
  fireEvent.click(where.getByRole("button", { name }));
  await settle();
}

test("the settings are a tab of the project, with a card for each matter", async () => {
  giveProject({ description: "Lots." });
  await open();
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  expect(page().getByRole("link", { name: "Settings" }).getAttribute("aria-current")).toBe(
    "page",
  );
  const titles = page()
    .getAllByRole("heading", { level: 2 })
    .map((title) => title.textContent);
  expect(titles).toEqual([
    "Project",
    "Instructions",
    "Coordinator and threads",
    "Memory",
    "Skills",
    "Repository",
    "Folders",
    "Links",
    "Files",
    "Archive",
  ]);
  expect(card("Project").getByText("Lots.")).toBeTruthy();
});

test("the description of a project is changed", async () => {
  giveProject();
  await open();
  await press("Change", card("Project"));
  fill("Description", "Fees of a car park.");
  await press("Keep");
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { description: "Fees of a car park." } },
  ]);
  expect(page().queryByLabelText("Description")).toBeNull();
});

test("the instructions of a project are changed", async () => {
  giveProject({ instructions: "Write English.\nTest first." });
  await open();
  expect(page().getByText(/Write English/).className).toBe("written");
  await press("Edit");
  fill("Instructions", "Write German.");
  await press("Keep");
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { instructions: "Write German." } },
  ]);
  giveProject({ instructions: "Write German." });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText("Write German.")).toBeTruthy();
});

test("a draft of the instructions can be dropped", async () => {
  giveProject();
  await open();
  await press("Edit");
  fill("Instructions", "Write German.");
  await press("Cancel");
  expect(page().getByText("None yet.")).toBeTruthy();
  expect(server.sent).toEqual([]);
});

test("how the project works with its coordinator is shown and changed", async () => {
  giveProject({ repository: "Parking", papers: ["docs"], threads_at_work: 1 });
  await open();
  const facts = page().getByRole("region", { name: "Coordinator and threads" });
  expect(facts.textContent).toContain(
    "answered by the coordinator, a person when it is unsure",
  );
  expect(facts.textContent).toContain("1 thread");
  await press("Change", card("Coordinator and threads"));
  fill("Who confirms the result of a thread", "manual");
  fill("Who answers the question of a thread", "ai");
  fill("Its model", " strong ");
  fill("Threads that work side by side", "4");
  fill("Papers that the coordinator reads", "docs\n\n README.md \n");
  fireEvent.click(page().getByLabelText(/hears when a thread/));
  await press("Keep the settings");
  expect(server.sent).toEqual([
    {
      method: "PATCH",
      path: PATH,
      body: {
        results: "manual",
        questions: "ai",
        memory: "auto",
        coordinator: null,
        coordinator_model: "strong",
        notices: false,
        threads_at_work: 4,
        papers: ["docs", "README.md"],
      },
    },
  ]);
  expect(page().queryByLabelText("Its model")).toBeNull();
});

test("a person says who decides on the memory", async () => {
  giveProject({ memory: "auto" });
  await open();
  const facts = page().getByRole("region", { name: "Coordinator and threads" });
  expect(facts.textContent).toContain(
    "taken into the memory by the coordinator, a person when it is unsure",
  );
  await press("Change", card("Coordinator and threads"));
  const who = page().getByLabelText<HTMLSelectElement>("Who takes a point into the memory");
  expect([...who.options].map((one) => one.value)).toEqual(["manual", "auto"]);
  fill("Who takes a point into the memory", "manual");
  await press("Keep the settings");
  expect(server.sent[0]?.body).toMatchObject({ memory: "manual", results: "auto" });
});

test("a person sets how much of the memory goes along with a task", async () => {
  giveProject({ pinned_size: 4_000, thread_points_size: 2_000 });
  await open();
  const facts = page().getByRole("region", { name: "Memory" });
  const [pinned, ofThread] = [4_000, 2_000].map((one) => one.toLocaleString());
  expect(facts.textContent).toContain(
    `up to ${String(pinned)} characters of pinned entries, and up to ${String(ofThread)} of the`,
  );
  await press("Change", card("Memory"));
  fill("Characters of the pinned entries", "500");
  fill("Characters of the points of a thread", "0");
  const detail = "The pinned entries have 612 characters.";
  server.answers.set(PATH, { status: 409, body: { detail } });
  await press("Keep the settings");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(PATH);
  await press("Keep the settings");
  expect(server.sent.at(-1)?.body).toEqual({
    pinned_size: 500,
    thread_points_size: 0,
    archive_size: 10_000_000,
  });
  expect(page().queryByLabelText("Characters of the pinned entries")).toBeNull();
});

test("a server without a memory has no settings for it", async () => {
  const older = aProject("parking");
  delete older.memory;
  delete older.pinned_size;
  delete older.thread_points_size;
  delete older.archive_size;
  server.gives.set(PATH, older);
  await open();
  expect(page().queryByRole("region", { name: "Memory" })).toBeNull();
  await press("Change", card("Coordinator and threads"));
  expect(page().queryByLabelText("Who takes a point into the memory")).toBeNull();
});

test("settings that the server refuses stay in the form", async () => {
  giveProject({ notices: false });
  await open();
  expect(page().getByText("the coordinator hears of nothing")).toBeTruthy();
  await press("Change", card("Coordinator and threads"));
  // Without a repository there is nothing to read.
  expect(page().queryByLabelText("Papers that the coordinator reads")).toBeNull();
  fill("Type of the coordinator", "other");
  const detail = "There is no agent type other.";
  server.answers.set(PATH, { status: 409, body: { detail } });
  await press("Keep the settings");
  expect(page().getByRole("alert").textContent).toBe(detail);
  expect(page().getByLabelText<HTMLInputElement>("Type of the coordinator").value).toBe(
    "other",
  );
});

test("the page says on which repository the project works", async () => {
  giveProject();
  await open();
  expect(card("Repository").getByText(/The agents work on text alone/)).toBeTruthy();
  expect(card("Repository").queryByRole("button")).toBeNull();
  giveProject({ repository: "Parking", lasting_branches: true });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText("Parking")).toBeTruthy();
  expect(page().getByText("what is checked out")).toBeTruthy();
  expect(page().getByText("each thread has one with a lasting name")).toBeTruthy();
});

const REMOTE = "https://git.example.org/one/parking.git";

test("the remote of a project is entered and taken away", async () => {
  giveProject({ repository: "Parking" });
  await open();
  expect(page().queryByText("Credential")).toBeNull();
  await press("Change", card("Repository"));
  fill("Address of the remote", REMOTE);
  fill("Threads start at the branch", " team/next ");
  await press("Keep the settings");
  expect(server.sent[0]?.body).toEqual({
    start_branch: "team/next",
    lasting_branches: false,
    moves_start: false,
    remote: REMOTE,
  });

  giveProject({ repository: "Parking", remote: REMOTE });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText(REMOTE)).toBeTruthy();
  expect(page().getByText("the branch that the remote names")).toBeTruthy();
  await press("Change", card("Repository"));
  // An address that stays is not sent.
  await press("Keep the settings");
  expect(server.sent[1]?.body).not.toHaveProperty("remote");
  await press("Change", card("Repository"));
  fill("Address of the remote", "");
  await press("Keep the settings");
  expect(server.sent[2]?.body).toMatchObject({ remote: null });
});

test("the credential for the remote is set and never shown", async () => {
  giveProject({ repository: "Parking", remote: REMOTE });
  await open();
  const path = `${PATH}/credential`;
  expect(card("Repository").getByText("none")).toBeTruthy();
  await press("Enter a credential");
  const field = page().getByLabelText<HTMLInputElement>("Token or password");
  expect(field.type).toBe("password");
  const secret = "made up for this test";
  fill("Token or password", secret);
  const detail = "The server has no key to encrypt a credential with.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press("Keep the credential");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(path);
  fill("Name of the user", "one");
  await press("Keep the credential");
  expect(server.sent).toEqual([
    { method: "PUT", path, body: { secret } },
    { method: "PUT", path, body: { secret, user: "one" } },
  ]);

  giveProject({ repository: "Parking", remote: REMOTE, has_credential: true });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText("stored. Nobody can read it here again.")).toBeTruthy();
  await press("Replace the credential");
  expect(page().getByLabelText<HTMLInputElement>("Token or password").value).toBe("");
  await press("Cancel");
  await press("Remove it");
  expect(page().getByText(/^Remove the credential\?/)).toBeTruthy();
  await press("Keep it");
  expect(server.sent).toHaveLength(2);
  await press("Remove it");
  await press("Remove the credential");
  expect(server.sent[2]).toEqual({ method: "DELETE", path, body: undefined });
});

test("a server that knows no remote and no archive yet breaks no page", async () => {
  const project: Partial<Project> = aProject("parking", { repository: "Parking" });
  delete project.remote;
  delete project.has_credential;
  delete project.archived_at;
  server.gives.set(PATH, project);
  await open();
  expect(page().getByText("what is checked out")).toBeTruthy();
  expect(page().queryByText("Remote")).toBeNull();
  await press("Change", card("Repository"));
  await press("Keep the settings");
  expect(server.sent[0]?.body).not.toHaveProperty("remote");
  expect(card("Archive").getByText("This server has no archive yet.")).toBeTruthy();
  expect(card("Archive").queryByRole("button")).toBeNull();
});

test("a project goes into the archive, and the server says what is still open", async () => {
  giveProject();
  await open();
  const path = `${PATH}/archive`;
  const detail = "The project has open work. Runs at work: 2. Runs waiting in a line: 2.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press("Archive the project");
  expect(card("Archive").getByRole("alert").textContent).toBe(detail);
  server.answers.delete(path);
  await press("Archive the project");
  expect(server.sent[1]).toEqual({ method: "POST", path, body: undefined });
  expect(card("Archive").queryByRole("alert")).toBeNull();

  giveProject({ archived_at: "2026-01-03T03:04:05Z" });
  await tell({ what: "project", project_id: "parking" });
  expect(card("Archive").getByText(/is in the archive since/)).toBeTruthy();
  expect(page().getByText("archived").className).toBe("chip idle");
  // Its settings can still be changed.
  expect(card("Project").getByRole("button", { name: "Change" })).toBeTruthy();
});

test("a project comes back from the archive, under a new name when its own is taken", async () => {
  giveProject({ archived_at: "2026-01-03T03:04:05Z" });
  await open();
  const path = `${PATH}/take-back`;
  expect(page().queryByLabelText("New name")).toBeNull();
  const detail = "Another project has this name.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press("Take the project back");
  expect(card("Archive").getByRole("alert").textContent).toBe(detail);
  expect(page().getByLabelText<HTMLInputElement>("New name").value).toBe("parking");
  server.answers.delete(path);
  fill("New name", "parking-2");
  await press("Take the project back");
  expect(server.sent).toEqual([
    { method: "POST", path, body: undefined },
    { method: "POST", path, body: { name: "parking-2" } },
  ]);
});

test("the place of the files is changed while the project has none", async () => {
  giveProject();
  server.gives.set(`${PATH}/files`, []);
  await open();
  expect(card("Files").getByText("at the server")).toBeTruthy();
  expect(card("Files").getByText("none")).toBeTruthy();
  expect(card("Files").getByText(/can change while the project has no files/)).toBeTruthy();
  await press("Change", card("Files"));
  fill("The files of the project lie", "disk");
  await press("Keep the place");
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { files_at: "disk" } },
  ]);
  giveProject({ files_at: "disk" });
  await tell({ what: "project", project_id: "parking" });
  expect(card("Files").getByText("on a disk of the workers")).toBeTruthy();
});

test("the place of the files stays once the project has files", async () => {
  giveProject();
  server.gives.set(`${PATH}/files`, [aFile("fees.csv"), aFile("notes.md")]);
  await open();
  expect(card("Files").queryByRole("button", { name: "Change" })).toBeNull();
  expect(card("Files").getByText(/stays as it is, since the project has files/)).toBeTruthy();
  const files = card("Files").getByRole("link", { name: "2 files" });
  expect(files.getAttribute("href")).toBe("#/projects/parking/files");
});

test("the card says why the server refused another place", async () => {
  giveProject();
  server.gives.set(`${PATH}/files`, []);
  server.answers.set(PATH, {
    status: 409,
    body: { detail: "The project has files. Their place stays." },
  });
  await open();
  await press("Change", card("Files"));
  fill("The files of the project lie", "disk");
  await press("Keep the place");
  expect(card("Files").getByRole("alert").textContent).toBe(
    "The project has files. Their place stays.",
  );
  await press("Cancel", card("Files"));
  expect(card("Files").getByText("at the server")).toBeTruthy();
});

test("the place of the files is not offered before the files are known", async () => {
  giveProject();
  await open();
  // The path of the files gives nothing here, as on a server of an earlier version.
  expect(card("Files").getByText("loading")).toBeTruthy();
  expect(card("Files").queryByRole("button", { name: "Change" })).toBeNull();
});

test("the folders that the agents read are shown and changed", async () => {
  giveProject({ folders: ["plans"] });
  await open();
  const names = within(card("Folders").getByRole("list", { name: "Folders of the project" }));
  expect(names.getAllByRole("listitem").map((one) => one.textContent)).toEqual(["plans"]);
  expect(card("Folders").getByText(/papers that the agents of the project read/)).toBeTruthy();
  await press("Change", card("Folders"));
  fill("Folders that the agents read", "plans\n\n Contracts_2026 \n");
  await press("Keep the folders");
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { folders: ["plans", "Contracts_2026"] } },
  ]);
  expect(page().queryByLabelText("Folders that the agents read")).toBeNull();
});

test("a project without folders says so, and all of them can be taken away", async () => {
  giveProject({ folders: [] });
  await open();
  expect(card("Folders").getByText(/^None\./)).toBeTruthy();
  giveProject({ folders: ["plans"] });
  await tell({ what: "project", project_id: "parking" });
  await press("Change", card("Folders"));
  fill("Folders that the agents read", "");
  await press("Keep the folders");
  expect(server.sent).toEqual([{ method: "PATCH", path: PATH, body: { folders: [] } }]);
});

test("a name of a folder that the server refuses is not sent", async () => {
  giveProject({ folders: [] });
  await open();
  await press("Change", card("Folders"));
  fill("Folders that the agents read", "plans\ntemp");
  expect(card("Folders").getByRole("alert").textContent).toMatch(/part of a workplace/);
  const keep = card("Folders").getByRole("button", { name: "Keep the folders" });
  expect(keep).toHaveProperty("disabled", true);
  fireEvent.submit(page().getByRole("form", { name: "Change the folders" }));
  await settle();
  expect(server.sent).toEqual([]);
  fill("Folders that the agents read", "plans\nplans");
  expect(card("Folders").getByRole("alert").textContent).toBe("A name stands there twice.");
  await press("Cancel", card("Folders"));
  expect(card("Folders").getByText(/^None\./)).toBeTruthy();
});

test("a server that knows no folders gets no card for them", async () => {
  const older = aProject("parking");
  delete older.folders;
  server.gives.set(PATH, older);
  await open();
  expect(page().queryByRole("region", { name: "Folders" })).toBeNull();
  expect(page().getByRole("region", { name: "Files" })).toBeTruthy();
});

function link(at: number) {
  return within(card("Links").getByRole("group", { name: `Link ${String(at)}` }));
}

function write(where: ReturnType<typeof link>, label: string, value: string) {
  fireEvent.change(where.getByLabelText(label), { target: { value } });
}

test("the links that the agents read are shown with their marks", async () => {
  giveProject({
    links: [
      { name: "docs", address: "https://docs.example.org/guide", inside: false },
      { name: "wiki", address: "http://wiki.example:8080/", inside: true },
    ],
  });
  await open();
  const links = within(card("Links").getByRole("list", { name: "Links of the project" }));
  expect(links.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "docshttps://docs.example.org/guide",
    "wikihttp://wiki.example:8080/inside the network",
  ]);
  // An address is shown and is no link of the page.
  expect(card("Links").queryByRole("link")).toBeNull();
  expect(card("Links").getByText(/told the names and never the addresses/)).toBeTruthy();
});

test("a link is added, changed and removed, and all links go as one list", async () => {
  giveProject({
    links: [
      { name: "docs", address: "https://docs.example.org/guide", inside: false },
      { name: "old", address: "https://old.example.org/", inside: false },
    ],
  });
  await open();
  await press("Change", card("Links"));
  expect(link(1).getByLabelText("Name")).toHaveProperty("value", "docs");
  expect(link(1).getByText(/asks addresses inside its own network/)).toBeTruthy();
  write(link(1), "Address", " https://docs.example.org/v2 ");
  await press("Remove", link(2));
  await press("Add a link", card("Links"));
  write(link(2), "Name", "wiki");
  write(link(2), "Address", "http://127.0.0.1:8080/");
  fireEvent.click(link(2).getByLabelText(/may lead inside the network/));
  // A row that stays empty is no link.
  await press("Add a link", card("Links"));
  await press("Keep the links");
  expect(server.sent).toEqual([
    {
      method: "PATCH",
      path: PATH,
      body: {
        links: [
          { name: "docs", address: "https://docs.example.org/v2", inside: false },
          { name: "wiki", address: "http://127.0.0.1:8080/", inside: true },
        ],
      },
    },
  ]);
  expect(card("Links").queryByRole("form")).toBeNull();
});

test("a link that the server refuses is not sent", async () => {
  giveProject({ links: [] });
  await open();
  expect(card("Links").getByText(/^None\./)).toBeTruthy();
  await press("Change", card("Links"));
  expect(card("Links").getByText("The project names no link.")).toBeTruthy();
  await press("Add a link", card("Links"));
  write(link(1), "Name", "docs");
  expect(card("Links").getByRole("alert").textContent).toBe(
    "The link docs needs an address.",
  );
  const keep = () => card("Links").getByRole("button", { name: "Keep the links" });
  expect(keep()).toHaveProperty("disabled", true);
  write(link(1), "Address", "https://reader:word@docs.example.org/");
  expect(card("Links").getByRole("alert").textContent).toMatch(/holds a name or a password/);
  fireEvent.submit(page().getByRole("form", { name: "Change the links" }));
  await settle();
  expect(server.sent).toEqual([]);
  write(link(1), "Address", "https://docs.example.org/");
  expect(card("Links").queryByRole("alert")).toBeNull();
  expect(keep()).toHaveProperty("disabled", false);
  await press("Cancel", card("Links"));
  expect(card("Links").getByText(/^None\./)).toBeTruthy();
});

test("the card of the links says what the server answers to a refused link", async () => {
  giveProject({ links: [] });
  server.answers.set(PATH, {
    status: 422,
    body: {
      detail: [
        {
          loc: ["body", "links", 0, "address"],
          msg: "Value error, the address names no host",
        },
      ],
    },
  });
  await open();
  await press("Change", card("Links"));
  await press("Add a link", card("Links"));
  write(link(1), "Name", "docs");
  write(link(1), "Address", "https://docs.example.org/");
  await press("Keep the links");
  expect(card("Links").getByRole("alert").textContent).toBe(
    "The server does not take the field address: the address names no host",
  );
});

test("a project takes no more than 20 links", async () => {
  const links = Array.from({ length: 20 }, (_, at) => ({
    name: `link-${String(at)}`,
    address: "https://docs.example.org/",
    inside: false,
  }));
  giveProject({ links });
  await open();
  await press("Change", card("Links"));
  const add = card("Links").getByRole("button", { name: "Add a link" });
  expect(add).toHaveProperty("disabled", true);
});

test("a server that knows no links gets no card for them", async () => {
  const older = aProject("parking");
  delete older.links;
  server.gives.set(PATH, older);
  await open();
  expect(page().queryByRole("region", { name: "Links" })).toBeNull();
  expect(page().getByRole("region", { name: "Folders" })).toBeTruthy();
});

test("a repository that the system makes says where the work lies", async () => {
  giveProject({ repository: "parking_1f2e", makes_repository: true });
  await open();
  expect(card("Repository").getByText("parking_1f2e")).toBeTruthy();
  const words = card("Repository").getByText(/The system makes this repository/);
  expect(words.textContent).toMatch(/in the folder of repositories of the workers/);
  expect(words.textContent).toMatch(/no remote, so the work lies in that folder alone\.$/);

  // With a remote the work does not lie in the folder alone.
  giveProject({
    repository: "parking_1f2e",
    makes_repository: true,
    remote: "https://git.example.org/one/parking.git",
  });
  await tell({ what: "project", project_id: "parking" });
  expect(card("Repository").getByText(/The system makes this repository/).textContent).not.toMatch(
    /no remote/,
  );

  // A repository that a person named says nothing of that kind.
  giveProject({ repository: "Parking" });
  await tell({ what: "project", project_id: "parking" });
  expect(card("Repository").queryByText(/The system makes this repository/)).toBeNull();
});

test("a project says whether a taken result moves the start of new threads", async () => {
  giveProject({ repository: "Parking" });
  await open();
  expect(card("Repository").getByText("stay on the branches of their threads")).toBeTruthy();
  await press("Change", card("Repository"));
  const moves = page().getByLabelText<HTMLInputElement>(/moves the branch that threads start/);
  expect(moves.checked).toBe(false);
  expect(
    card("Repository").getByText(
      /only while that branch is checked out nowhere, and it does nothing with a remote/,
    ),
  ).toBeTruthy();
  fireEvent.click(moves);
  await press("Keep the settings");
  expect(server.sent[0]?.body).toEqual({
    start_branch: null,
    lasting_branches: false,
    moves_start: true,
  });
  giveProject({ repository: "Parking", moves_start: true });
  await tell({ what: "project", project_id: "parking" });
  expect(
    card("Repository").getByText("a result that is taken moves the start of new threads"),
  ).toBeTruthy();

  // With a remote nothing moves, whatever the setting says.
  giveProject({
    repository: "Parking",
    moves_start: true,
    remote: "https://git.example.org/one/parking.git",
  });
  await tell({ what: "project", project_id: "parking" });
  expect(card("Repository").getByText(/nothing moves with a remote/)).toBeTruthy();
});

test("a repository that the system makes always moves its start", async () => {
  giveProject({ repository: "parking_1f2e", makes_repository: true, moves_start: true });
  await open();
  expect(card("Repository").getByText(/That is fixed for a repository that the system makes/)).toBeTruthy();
  await press("Change", card("Repository"));
  // It is no switch there, and nothing is sent about it.
  expect(page().queryByLabelText(/moves the branch that threads start/)).toBeNull();
  await press("Keep the settings");
  expect(server.sent[0]?.body).not.toHaveProperty("moves_start");
});

test("a server that knows no moving of the start gets no word and no switch for it", async () => {
  const older = aProject("parking", { repository: "Parking" });
  delete older.moves_start;
  server.gives.set(PATH, older);
  await open();
  expect(card("Repository").queryByText("Results")).toBeNull();
  await press("Change", card("Repository"));
  expect(page().queryByLabelText(/moves the branch that threads start/)).toBeNull();
  await press("Keep the settings");
  expect(server.sent[0]?.body).not.toHaveProperty("moves_start");
});
