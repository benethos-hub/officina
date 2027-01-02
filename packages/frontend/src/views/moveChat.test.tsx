import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Chat, FileOfText, Project, RunOfThread, Thread } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aChatPage,
  aProject,
  aRunOf,
  aThread,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { CHATS, ALL_SETTINGS, chatAddress, threadAddress } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/chats", aChatPage([]));
  server.gives.set("/api/projects", [
    own("invoice-export"),
    own("old", { archived_at: "2026-01-02T03:04:05Z" }),
    own("parking"),
  ]);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/chats/c1";
/** The user whom a test reads the page as, unless it names one. */
const READER = { id: "reader", name: "Reader" };
const CHART: FileOfText = {
  id: "f1",
  name: "chart.png",
  version: 1,
  kind: "image/png",
  size: 2_000,
  named_before: null,
};

/** A project of the one who reads the page. */
function own(name: string, changes: Partial<Project> = {}): Project {
  return aProject(name, { owner: READER, ...changes });
}

function aText(place: number, changes: Partial<RunOfThread> = {}): RunOfThread {
  return aRunOf("c1", place, {
    project_id: null,
    project: null,
    state: "finished",
    answer: "Yes.",
    ...changes,
  });
}

function give(runs: RunOfThread[]) {
  const chat: Chat = {
    id: "c1",
    title: "Tables",
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: null,
    access: "owner",
    runs,
  };
  server.gives.set(PATH, chat);
}

/** Open the chat and the form that takes it into a project. */
async function open() {
  window.location.hash = chatAddress("c1");
  render(<App />);
  await join();
  fireEvent.click(screen.getByRole("button", { name: "Continue in a project" }));
  await settle();
  return within(screen.getByRole("form", { name: "Continue in a project" }));
}

function follows() {
  return within(screen.getByRole("list", { name: "What follows" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);
}

test("the form offers the projects that take a chat and says what follows", async () => {
  give([aText(1)]);
  const form = await open();
  const project = form.getByRole<HTMLSelectElement>("combobox", { name: "Project" });
  expect([...project.options].map((option) => option.textContent)).toEqual([
    "invoice-export",
    "parking",
  ]);
  expect(follows()).toEqual([
    "The chat becomes a thread of invoice-export and leaves the list of the chats.",
    "The next task goes to the agents of the project. They get its instructions, and its repository when it has one.",
    "From then on everybody with access to the project sees the whole chat and its files, and there is no way back.",
  ]);
  expect(form.getByRole("button", { name: "Continue in invoice-export" })).toBeTruthy();
});

test("the projects in which the user can write are offered too, each with its owner", async () => {
  const kim = { id: "u2", name: "Kim" };
  server.gives.set("/api/projects", [
    own("parking"),
    aProject("parking-of-kim", { name: "parking", owner: kim, access: "write" }),
    aProject("trains", { owner: kim, access: "read" }),
  ]);
  give([aText(1)]);
  const form = await open();
  const project = form.getByRole<HTMLSelectElement>("combobox", { name: "Project" });
  expect([...project.options].map((option) => option.textContent)).toEqual([
    "parking",
    "parking, of Kim",
  ]);
});

test("the form says that those who share the chat lose it", async () => {
  const line =
    "Those you shared the chat with lose their access to it. Who has access to the project sees it there.";
  server.gives.set(`${PATH}/members`, { members: [] });
  give([aText(1)]);
  await open();
  expect(follows()).not.toContain(line);
  // The owner shares it in another window.
  const kim = {
    user: { id: "u2", name: "Kim" },
    access: "read",
    shared_at: "2026-01-02T03:04:05Z",
  };
  server.gives.set(`${PATH}/members`, { members: [kim] });
  await tell({ what: "thread", thread_id: "c1" });
  expect(follows()).toContain(line);
});

test("the button and what follows say whose the picked project is", async () => {
  const ofKim = { name: "parking", owner: { id: "u2", name: "Kim" } };
  server.gives.set("/api/projects", [
    own("parking"),
    aProject("parking-of-kim", { ...ofKim, access: "write" }),
  ]);
  give([aText(1)]);
  const form = await open();
  fireEvent.change(form.getByRole("combobox", { name: "Project" }), {
    target: { value: "parking-of-kim" },
  });
  expect(form.getByRole("button", { name: "Continue in parking, of Kim" })).toBeTruthy();
  expect(follows()[0]).toMatch(/a thread of parking, of Kim and/);
});

test("no other project takes the place of the picked one when that goes", async () => {
  give([aText(1)]);
  const form = await open();
  const project = form.getByRole<HTMLSelectElement>("combobox", { name: "Project" });
  fireEvent.change(project, { target: { value: "parking" } });
  server.gives.set("/api/projects", [own("invoice-export"), own("trains")]);
  await tell({ what: "project", project_id: "parking" });
  expect([...project.options].map((option) => option.textContent)).toEqual([
    "Pick a project",
    "invoice-export",
    "trains",
  ]);
  expect(project.selectedOptions[0]?.textContent).toBe("Pick a project");
  const go = form.getByRole<HTMLButtonElement>("button", { name: "Continue in the project" });
  expect(go.disabled).toBe(true);
  expect(form.queryByRole("list", { name: "What follows" })).toBeNull();
  fireEvent.change(project, { target: { value: "trains" } });
  expect(form.getByRole<HTMLButtonElement>("button", { name: "Continue in trains" }).disabled).toBe(
    false,
  );
});

test("the chat goes into the picked project and the page shows its thread", async () => {
  give([aText(1, { attachments: [CHART] })]);
  const form = await open();
  fireEvent.change(form.getByRole("combobox", { name: "Project" }), {
    target: { value: "parking" },
  });
  expect(follows()[2]).toBe(
    "Its file becomes a file of the project. A file whose name is taken there gets a number behind its name.",
  );
  server.gives.delete(PATH);
  server.gives.set("/api/threads/c1", aThread("c1"));
  server.answers.set(`${PATH}/move`, { status: 200, body: aThread("c1") });
  fireEvent.click(form.getByRole("button", { name: "Continue in parking" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "POST", path: `${PATH}/move`, body: { project_id: "parking" } },
  ]);
  expect(window.location.hash).toBe(threadAddress("c1"));
});

test("a new project gets a name and the choice of a repository", async () => {
  give([aText(1)]);
  const form = await open();
  fireEvent.click(form.getByRole("button", { name: "A new project" }));
  const go = form.getByRole<HTMLButtonElement>("button", {
    name: "Enter the project and continue there",
  });
  expect(go.disabled).toBe(true);
  expect(follows()[0]).toBe(
    "The chat becomes a thread of the new project and leaves the list of the chats.",
  );
  expect(
    form.getByRole("link", { name: "settings for all projects" }).getAttribute("href"),
  ).toBe(ALL_SETTINGS);
  fireEvent.change(form.getByRole("textbox", { name: "Name" }), {
    target: { value: "table-files" },
  });
  fireEvent.click(form.getByRole("button", { name: "An empty one" }));
  expect(follows()[0]).toMatch(/a thread of table-files/);
  server.answers.set(`${PATH}/move`, { status: 200, body: aThread("c1") });
  fireEvent.click(go);
  await settle();
  expect(server.sent.map((one) => one.body)).toEqual([
    { new_project: { name: "table-files", makes_repository: true } },
  ]);
});

const REMOTE = "https://git.example.org/team/tables.git";

/** Ask for a new project whose repository is at a Git server. */
async function moveToRepositoryOfServer() {
  give([aText(1)]);
  const form = await open();
  // Without a project there is no choice, and the form asks for a new one.
  const another = form.queryByRole("button", { name: "A new project" });
  if (another !== null) fireEvent.click(another);
  fireEvent.change(form.getByRole("textbox", { name: "Name" }), {
    target: { value: "table-files" },
  });
  fireEvent.click(form.getByRole("button", { name: "From a Git server" }));
  const go = form.getByRole<HTMLButtonElement>("button", {
    name: "Enter the project and continue there",
  });
  // A Git server needs the address.
  expect(go.disabled).toBe(true);
  fireEvent.change(form.getByLabelText("Address of the repository"), {
    target: { value: "team/tables" },
  });
  expect(form.getByRole("alert").textContent).toMatch(/begins with http/);
  expect(go.disabled).toBe(true);
  fireEvent.change(form.getByLabelText("Address of the repository"), {
    target: { value: REMOTE },
  });
  fireEvent.change(form.getByLabelText("Token or password"), {
    target: { value: "0123456789" },
  });
  server.answers.set(`${PATH}/move`, {
    status: 200,
    body: aThread("c1", { project_id: "tables" }),
  });
  server.gives.set("/api/threads/c1", aThread("c1", { project_id: "tables" }));
  return { form, go };
}

test("a chat goes into a new project with a repository of a Git server", async () => {
  const { go } = await moveToRepositoryOfServer();
  fireEvent.click(go);
  await settle();
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: `${PATH}/move`,
      body: {
        new_project: { name: "table-files", makes_repository: false, remote: REMOTE },
      },
    },
    {
      method: "PUT",
      path: "/api/projects/tables/credential",
      body: { secret: "0123456789" },
    },
  ]);
  expect(window.location.hash).toBe(threadAddress("c1"));
});

test("a person who leaves while the chat moves stays where they went", async () => {
  const { go } = await moveToRepositoryOfServer();
  const body = aThread("c1", { project_id: "tables" });
  const during = () => {
    window.location.hash = CHATS;
  };
  server.answers.set(`${PATH}/move`, { status: 200, body, during });
  fireEvent.click(go);
  await settle();
  expect(server.sent).toHaveLength(2);
  expect(window.location.hash).toBe(CHATS);
});

/** The chat is a thread from the first request on, and the news of it come before the answer. */
function moveIsToldAtOnce() {
  const path = `${PATH}/move`;
  const during = () => {
    server.gives.delete(PATH);
    const news = { what: "thread", run_id: null, thread_id: "c1", project_id: "tables" };
    FakeSocket.to("/api/live/changes").send(news);
  };
  server.answers.set(path, { status: 200, ...server.answers.get(path), during });
}

test("a credential that is not stored is said after the chat has moved", async () => {
  // The user has no other project, so the new one is the first of the list.
  server.gives.set("/api/projects", []);
  const { form, go } = await moveToRepositoryOfServer();
  moveIsToldAtOnce();
  const detail = "The server keeps no credentials.";
  server.answers.set("/api/projects/tables/credential", { status: 409, body: { detail } });
  fireEvent.click(go);
  await settle();
  server.gives.set("/api/projects", [own("tables")]);
  await tell({ what: "project", project_id: "tables" });
  const said = form.getByRole("alert");
  expect(said.textContent).toContain(`its credential was not stored. ${detail}`);
  expect(within(said).getByRole("link").getAttribute("href")).toBe(
    "#/projects/tables/settings",
  );
  expect(go.disabled).toBe(true);
  expect(form.getByRole("textbox", { name: "Name" })).toBeTruthy();
  expect(window.location.hash).toBe(chatAddress("c1"));
  // There is no chat any more in which a person could stay.
  fireEvent.click(form.getByRole("button", { name: "Stay in the chat" }));
  await waitFor(() => {
    expect(window.location.hash).toBe(threadAddress("c1"));
  });
});

test("a chat that somebody else moved leads to its thread, also with the form open", async () => {
  give([aText(1)]);
  await open();
  server.gives.delete(PATH);
  server.gives.set("/api/threads/c1", aThread("c1"));
  await tell({ what: "thread", thread_id: "c1", project_id: "parking" });
  await waitFor(() => {
    expect(window.location.hash).toBe(threadAddress("c1"));
  });
});

test("a move that is refused since the chat is gone leads to its thread", async () => {
  give([aText(1)]);
  const form = await open();
  const answer = { status: 404, body: { detail: "There is no such chat." } };
  server.answers.set(`${PATH}/move`, answer);
  server.gives.set("/api/threads/c1", aThread("c1"));
  server.gives.delete(PATH);
  fireEvent.click(form.getByRole("button", { name: /^Continue in/ }));
  await settle();
  await tell({ what: "thread", thread_id: "c1", project_id: "parking" });
  await waitFor(() => {
    expect(window.location.hash).toBe(threadAddress("c1"));
  });
});

test("without a project the form asks for a new one alone", async () => {
  server.gives.set("/api/projects", []);
  give([aText(1)]);
  const form = await open();
  expect(form.queryByRole("button", { name: "A project that is there" })).toBeNull();
  expect(form.getByRole("textbox", { name: "Name" })).toBeTruthy();
});

test("a chat whose agent still answers stays where it is", async () => {
  give([aText(1), aText(2, { state: "waiting", answer: null })]);
  const form = await open();
  expect(form.getByRole("alert").textContent).toBe(
    "The agent still answers. The chat can go on in a project once it is done.",
  );
  expect(form.queryByRole("list", { name: "What follows" })).toBeNull();
  const go = form.getByRole<HTMLButtonElement>("button", { name: /^Continue in/ });
  expect(go.disabled).toBe(true);
});

test("the form says why the server did not take the chat there", async () => {
  give([aText(1)]);
  server.answers.set(`${PATH}/move`, {
    status: 409,
    body: { detail: "The project is in the archive." },
  });
  const form = await open();
  fireEvent.click(form.getByRole("button", { name: /^Continue in/ }));
  await settle();
  expect(form.getByRole("alert").textContent).toBe("The project is in the archive.");
  expect(window.location.hash).toBe(chatAddress("c1"));
  fireEvent.click(form.getByRole("button", { name: "Stay in the chat" }));
  expect(screen.queryByRole("form", { name: "Continue in a project" })).toBeNull();
});

test("a thread that began as a chat shows where the chat ended", async () => {
  const moved: Thread = {
    ...aThread("c1", { title: "Tables" }),
    from_chat: { after_run: 2, moved_at: "2026-01-05T08:00:00Z" },
  };
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set("/api/threads/c1", moved);
  server.gives.set("/api/threads/c1/runs", [
    aRunOf("c1", 1, { state: "finished" }),
    aRunOf("c1", 2, {
      state: "finished",
      attachments: [{ ...CHART, name: "chart-2.png", named_before: "chart.png" }],
    }),
    aRunOf("c1", 3, { state: "finished" }),
  ]);
  window.location.hash = threadAddress("c1");
  render(<App />);
  await join();
  const runs = screen.getByRole("log", { name: "The runs of the thread" });
  const entries = [...(runs.querySelector(".entries")?.children ?? [])];
  expect(
    entries.map((entry) => entry.getAttribute("aria-label") ?? entry.querySelector("b")?.textContent),
  ).toEqual(["Run 1", "Run 2", "Here a chat became a thread of parking", "Run 3"]);
  expect(runs.querySelector(".historymark time")?.getAttribute("datetime")).toBe(
    "2026-01-05T08:00:00Z",
  );
  const files = within(within(runs).getByRole("group", { name: "Files that went with the text" }));
  expect(files.getByText("chart-2.png")).toBeTruthy();
  expect(files.getByText("Sent as chart.png")).toBeTruthy();
});
