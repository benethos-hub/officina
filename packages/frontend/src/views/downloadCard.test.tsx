import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { RepositoryPack } from "../api/repositoryPack";
import type { Project } from "../api/types";
import { App } from "../App";
import {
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

const PATH = "/api/projects/parking";
const PACK = `${PATH}/repository-pack`;

function giveProject(changes: Partial<Project> = {}) {
  server.gives.set(PATH, aProject("parking", changes));
}

/** A project with a repository, and what the server says about its pack. */
function givePack(pack: RepositoryPack | null, changes: Partial<Project> = {}) {
  giveProject({ repository: "parking", ...changes });
  server.gives.set(PACK, pack);
}

async function open() {
  window.location.hash = "#/projects/parking/settings";
  render(<App />);
  await join();
}

function card() {
  const main = within(screen.getByRole("main"));
  return within(main.getByRole("region", { name: "Download" }));
}

async function press(name: string) {
  fireEvent.click(card().getByRole("button", { name }));
  await settle();
}

function state() {
  return card().getByRole("status").textContent;
}

function canDownload() {
  return card().queryByRole("link", { name: "Download the project" }) !== null;
}

test("a project is taken along as one archive", async () => {
  giveProject();
  await open();
  const link = card().getByRole("link", { name: "Download the project" });
  expect(link.getAttribute("href")).toBe(`${PATH}/download`);
  expect(link.hasAttribute("download")).toBe(true);
});

test("the archive comes without the files that lie on a disk of the workers", async () => {
  giveProject({ files_at: "disk" });
  await open();
  const told = card().getByText(/^You get a ZIP archive without the files of the project\./);
  expect(told.textContent).toMatch(/They lie on a disk of the workers, and the server does/);
  expect(told.textContent).toMatch(/The archive lists what agents saved there\./);
  expect(told.textContent).not.toMatch(/every version of the attachments/);
  expect(told.textContent).toMatch(/and what happened in the threads and in the console\./);
  expect(canDownload()).toBe(true);
});

test("a project without a repository says nothing about one", async () => {
  giveProject();
  await open();
  const told = card().getByText(/the settings without the credential, the instructions, the/);
  expect(told.textContent).toMatch(/with every version of the attachments and the results\./);
  expect(told.textContent).toMatch(/A removed file is in it as long as it can be brought back\./);
  expect(told.textContent).toMatch(/The files stay as they are\./);
  expect(told.textContent).toMatch(/the memory with the notes of the coordinator, and what/);
  expect(told.textContent).toMatch(/happened in the threads and in the console\./);
  expect(told.textContent).toMatch(/of a password or a key is struck in these texts\.$/);
  expect(card().queryByRole("status")).toBeNull();
  expect(server.asked).not.toContain(PACK);
});

test("the repository is packed also when the files lie on a disk of the workers", async () => {
  givePack(null, { files_at: "disk" });
  await open();
  expect(state()).toMatch(/^The repository is not in it yet\./);
  expect(card().getByRole("button", { name: "Pack the repository" })).toBeTruthy();
  expect(canDownload()).toBe(true);
});

test("a server that packs no repository gets no button for it", async () => {
  giveProject({ repository: "parking" });
  await open();
  expect(card().getByText(/in these texts\. The repository is not in it\.$/)).toBeTruthy();
  expect(card().queryByRole("button")).toBeNull();
  expect(canDownload()).toBe(true);
});

test("a person has the repository packed and sees how far it is", async () => {
  givePack(null);
  await open();
  expect(state()).toMatch(/^The repository is not in it yet\./);

  server.answers.set(PACK, { status: 202, body: aPackAtWork() });
  server.gives.set(PACK, aPackAtWork());
  await press("Pack the repository");
  expect(server.sent).toEqual([{ method: "POST", path: PACK, body: undefined }]);
  // The card knows it from its own request, before the server tells a change.
  expect(state()).toMatch(/No worker has begun to pack it yet\./);
  expect(card().queryByRole("button")).toBeNull();
  expect(canDownload()).toBe(true);

  server.gives.set(PACK, aPackAtWork({ state: "packing" }));
  await tell({ what: "project", project_id: "parking" });
  expect(state()).toMatch(/^A worker began to pack the repository at /);
  expect(card().queryByRole("button")).toBeNull();

  server.gives.set(PACK, aPack());
  await tell({ what: "project", project_id: "parking" });
  // A person learns from the words which state it is, and that it does not follow the branch.
  expect(state()).toMatch(
    /^The repository is in it, as the folder repository\. It holds the branch main as it was when a worker packed it, at .+\. What changed after that is not in it\.$/,
  );
  expect(card().getByRole("button", { name: "Pack the repository again" })).toBeTruthy();
});

test("a pack names the state that it holds", async () => {
  givePack(aPack());
  await open();
  // The branch stands in the sentence and among the facts.
  expect(card().getAllByText("main")).toHaveLength(2);
  expect(card().getByText("0123456")).toBeTruthy();
  expect(card().getByText("1.2 MB")).toBeTruthy();
  const times = [...document.querySelectorAll("dd time")];
  expect(times.map((one) => one.getAttribute("datetime"))).toEqual([
    "2026-01-01T09:00:00Z",
    "2026-01-03T03:05:05Z",
  ]);
  expect(card().queryByText(/left out$/)).toBeNull();
  expect(card().queryByText(/fetched from the remote/)).toBeNull();
});

test("a pack of a repository with a remote can be older than the remote", async () => {
  givePack(aPack({ branch: null }), { remote: "https://git.example.org/parking.git" });
  await open();
  expect(card().getByText("none")).toBeTruthy();
  expect(card().getByText(/was fetched from the remote last\. The remote can be newer\.$/))
    .toBeTruthy();
});

test("a pack names each entry that it lacks, with the reason", async () => {
  givePack(
    aPack({
      left_out: [
        { path: "vendor/tables", what: "repository" },
        { path: "data/current", what: "link" },
        { path: "notes/a\u202eb.txt", what: "unsafe_name" },
      ],
      more_left_out: 4,
    }),
  );
  await open();
  expect(card().getByText("7 entries of the repository left out")).toBeTruthy();
  expect(card().getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "vendor/tables, a repository inside this one",
    "data/current, a link that leads out of the repository",
    "notes/a\\u{202e}b.txt, a name that is not safe to unpack",
    "and 4 more",
  ]);
});

test("a pack of no branch says so in other words", async () => {
  givePack(aPack({ branch: null }));
  await open();
  expect(state()).toContain("It holds the repository as it was when a worker packed it, at ");
});

test("a pack that failed says why, and a person can ask again", async () => {
  const reason = "Nobody fetched the remote yet. The first run of a thread does that.";
  givePack(aPackAtWork({ state: "failed", reason }));
  await open();
  expect(state()).toContain("Packing it failed");
  expect(state().endsWith(reason)).toBe(true);
  expect(canDownload()).toBe(true);
  expect(card().getByRole("button", { name: "Pack the repository again" })).toBeTruthy();
});

test("a pack that the server deleted leaves the card", async () => {
  givePack(aPack());
  await open();
  server.gives.set(PACK, null);
  await tell({ what: "project", project_id: "parking" });
  expect(state()).toMatch(/^The repository is not in it yet\./);
  expect(card().queryByText("0123456")).toBeNull();
});

test("the server says why it packs nothing", async () => {
  givePack(null, { makes_repository: true });
  const detail = "No run has begun yet, so there is no repository.";
  server.answers.set(PACK, { status: 409, body: { detail } });
  await open();
  await press("Pack the repository");
  expect(card().getByRole("alert").textContent).toBe(detail);
});

test("the card names a state that a person chose, and what packing again brings", async () => {
  const wanted = { kind: "tag", name: "v1" } as const;
  givePack(aPack({ wanted, branch: null }));
  await open();
  expect(state()).toMatch(/It holds the tag v1 as it was when a worker packed it, at /);
  expect(state()).toMatch(/Packed again, it is the one where a new thread starts\.$/);
  server.answers.set(PACK, { status: 202, body: aPackAtWork() });
  await press("Pack the repository again");
  expect(server.sent).toEqual([{ method: "POST", path: PACK, body: undefined }]);
});
